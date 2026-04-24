import re
import threading
from typing import List, Dict, Optional, Tuple, Callable

from g_python.hmessage import Direction

FIGURE_RE = re.compile(r'^(hr|hd|ch|lg|sh|ea|ha|fa|ca|wa)-\d+-\d+')
MOTTO_SKIP_RE = re.compile(r'^[A-Z]{3,4}\d')


def split_packet_fields(packet: bytes) -> List[Dict[str, object]]:
    parts: List[Dict[str, object]] = []
    for part in packet.split(b'\x02'):
        parts.append({
            'raw': part,
            'str': part.decode('iso-8859-1', errors='ignore').strip(),
        })
    return parts


def vl64_chunk_length(text: str) -> int:
    if not text:
        return 0
    length = (ord(text[0]) >> 3) & 7
    if length <= 0:
        length = 1
    return length


def decode_vl64(chunk: str) -> Optional[int]:
    if not chunk:
        return None
    try:
        vals = [ord(c) for c in chunk]
        first = vals[0]
        total_bytes = (first >> 3) & 7
        if total_bytes <= 0:
            total_bytes = 1
        negative = (first & 4) != 0
        value = first & 3
        shift = 2
        for b in vals[1:total_bytes]:
            value |= (b & 0x3F) << shift
            shift += 6
        if negative:
            value = -value
        return value
    except Exception:
        return None


def read_fixed_vl64_prefix(text: str, count: int) -> Tuple[List[str], str]:
    parts: List[str] = []
    remaining = text
    for _ in range(count):
        if not remaining:
            break
        length = vl64_chunk_length(remaining)
        current = remaining[:length]
        parts.append(current)
        remaining = remaining[length:]
    return parts, remaining


def prefix_count_from_live_block(text: str) -> int:
    if not text:
        return 3
    first_len = vl64_chunk_length(text)
    if first_len == 2:
        return 5
    return 3


def extract_entity_and_username(name_block: str, name_block_raw: bytes) -> Dict[str, object]:
    original = name_block
    working = name_block
    if working.startswith('@\\'):
        working = working[2:]

    num_ints = prefix_count_from_live_block(working)
    parsed_ints, remaining = read_fixed_vl64_prefix(working, num_ints)

    if not remaining and parsed_ints:
        remaining = parsed_ints.pop()

    if remaining is not None and len(remaining) <= 2 and parsed_ints:
        while parsed_ints and parsed_ints[-1].isalpha():
            candidate = parsed_ints[-1]
            if re.match(r'^[a-z]+[A-Z]$', candidate):
                break
            remaining = parsed_ints.pop() + remaining

    if parsed_ints and remaining:
        last_chunk = parsed_ints[-1]
        if len(last_chunk) <= 2 and last_chunk.isalpha() and remaining[0].isalpha():
            remaining = parsed_ints.pop() + remaining

    chat_id_raw = parsed_ints[-2] if len(parsed_ints) >= 2 else ''
    trade_id_raw = parsed_ints[-1] if len(parsed_ints) >= 1 else ''
    entity_id = ''.join(parsed_ints)

    token_hex = ''
    try:
        if name_block_raw:
            token_hex = name_block_raw[:4].hex()
    except Exception:
        token_hex = ''

    # Sanitize username: strip control characters and common noise left by VL64 prefixes
    if remaining is None:
        remaining = ''
    # Remove leading control bytes and common marker chars like '@' and '\\'
    remaining = re.sub(r'^[\x00-\x1F@\\]+', '', remaining)
    # Trim trailing control bytes
    remaining = re.sub(r'[\x00-\x1F]+$', '', remaining).strip()

    # If remaining still contains mixed noise, try to extract the most likely username token.
    # Allow letters, digits, dot, underscore and hyphen inside names.
    tokens = re.findall(r'[A-Za-z0-9_.\-]{2,}', remaining)
    if tokens:
        # If the whole remaining is a single token, keep it; otherwise prefer the last token
        if len(tokens) == 1 and tokens[0] == remaining:
            username = remaining
        else:
            username = tokens[-1]
    else:
        username = remaining

    # Collapse accidental duplicate leading characters (e.g., 'MMikka' -> 'Mikka')
    try:
        while len(username) >= 2 and username[0] == username[1]:
            username = username[1:]
    except Exception:
        pass

    return {
        'entity_id': entity_id,
        'chat_id_raw': chat_id_raw,
        'trade_id_raw': trade_id_raw,
        'chat_id': decode_vl64(chat_id_raw),
        'trade_id': decode_vl64(trade_id_raw),
        'username': username,
        'raw_name_block': original,
        'token_hex': token_hex,
    }


def parse_users28(packet: bytes) -> List[Dict[str, object]]:
    fields = split_packet_fields(packet)
    users: List[Dict[str, object]] = []

    for i, field in enumerate(fields):
        field_str = field['str']
        if not FIGURE_RE.match(field_str):
            continue
        name_block_str = fields[i - 1]['str'] if i > 0 else ''
        name_block_raw = fields[i - 1]['raw'] if i > 0 else b''
        parsed = extract_entity_and_username(name_block_str, name_block_raw)
        sex = fields[i + 1]['str'] if i + 1 < len(fields) else ''

        motto = ''
        if i + 2 < len(fields):
            candidate = fields[i + 2]['str']
            if (
                len(candidate) > 5
                and not MOTTO_SKIP_RE.match(candidate)
                and candidate not in {'Istd', 'std'}
            ):
                motto = candidate

        users.append({
            'username': parsed['username'],
            'trade_id': parsed['trade_id'],
            'trade_id_raw': parsed['trade_id_raw'],
            'chat_id': parsed['chat_id'],
            'chat_id_raw': parsed['chat_id_raw'],
            'entity_id': parsed['entity_id'],
            'figure': field_str,
            'sex': sex,
            'motto': motto,
            'token_hex': parsed.get('token_hex', ''),
        })

    users.sort(key=lambda u: (
        u.get('chat_id') if isinstance(u.get('chat_id'), int) and u.get('chat_id') is not None else -1,
        u.get('trade_id') if isinstance(u.get('trade_id'), int) and u.get('trade_id') is not None else -1,
        str(u.get('username', '')),
    ))
    return users


class UsersTracker:
    """Intercepts incoming packets and captures USERS-like payloads.

    This tracker no longer auto-parses and updates the UI. Instead it will
    pass the raw payload bytes to the `update_callback` so the GUI can display
    them for copy/load actions. The callback is invoked from the intercept
    thread, so GUI callbacks should schedule UI updates with `after(0, ...)`.
    """

    def __init__(self, ext, update_callback: Optional[Callable[[bytes], None]] = None):
        self.ext = ext
        self.update_callback = update_callback
        self.users: List[Dict[str, object]] = []
        self._lock = threading.Lock()
        self.captured_payloads: List[bytes] = []
        try:
            # Intercept all incoming packets and filter inside the handler.
            # Some servers use dynamic header ids; catching all ensures we
            # receive the USERS payload even if its header id isn't 28.
            self.ext.intercept(Direction.TO_CLIENT, self._on_message, -1, 'async')
        except Exception:
            # Best-effort: if intercept fails, keep object usable
            pass

    def _on_message(self, hmessage):
        try:
            raw = bytes(hmessage.packet)
            # Keep the full raw packet bytes (do not strip header bytes).
            # quick byte-level filter — only act when a figure prefix exists anywhere
            if not any(x in raw for x in (b'hd-', b'hr-', b'ch-', b'lg-', b'sh-', b'ea-', b'ha-', b'fa-', b'ca-', b'wa-')):
                return

            with self._lock:
                # store captured full packets (most recent first)
                self.captured_payloads.insert(0, raw)
                if len(self.captured_payloads) > 50:
                    self.captured_payloads.pop()

            if self.update_callback:
                try:
                    # deliver full raw bytes to callback (GUI should schedule after(0, ...))
                    self.update_callback(raw)
                except Exception:
                    pass
        except Exception:
            pass

    def get_users(self) -> List[Dict[str, object]]:
        with self._lock:
            return list(self.users)

    def get_captured_payloads(self) -> List[bytes]:
        with self._lock:
            return list(self.captured_payloads)
