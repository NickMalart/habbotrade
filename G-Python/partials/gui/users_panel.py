import re
import tkinter as tk
from tkinter import ttk, messagebox
from typing import List, Dict


class UsersPanel:
    def __init__(self, parent, on_request_users=None):
        self.parent = parent
        self.frame = tk.Frame(parent)
        self.frame.pack(fill='both', expand=True)

        toolbar = tk.Frame(self.frame)
        toolbar.pack(fill='x')
        self.refresh_btn = tk.Button(toolbar, text='Refresh Users', command=lambda: self._on_request_users(on_request_users))
        self.refresh_btn.pack(side='left')

        # Hex injection controls for quick testing: paste hex and press Inject
        self.sample_entry = tk.Entry(toolbar, width=48)
        self.sample_entry.pack(side='left', padx=(6, 0))
        self.inject_btn = tk.Button(toolbar, text='Inject Hex', command=self._on_inject_hex)
        self.inject_btn.pack(side='left', padx=(4, 0))

        # Captured packets list (G_USER) — user copies/loads into inject field
        captured_frame = tk.Frame(self.frame)
        captured_frame.pack(fill='x', padx=4, pady=(6, 4))
        tk.Label(captured_frame, text='Captured G_USER Packets:').pack(anchor='w')
        box_frame = tk.Frame(captured_frame)
        box_frame.pack(fill='x')
        self.captured_list = tk.Listbox(box_frame, height=6, exportselection=False)
        cl_vsb = ttk.Scrollbar(box_frame, orient='vertical', command=self.captured_list.yview)
        self.captured_list.configure(yscrollcommand=cl_vsb.set)
        cl_vsb.pack(side='right', fill='y')
        self.captured_list.pack(fill='x', expand=True, side='left')
        btn_frame = tk.Frame(captured_frame)
        btn_frame.pack(fill='x', pady=(4, 0))
        tk.Button(btn_frame, text='Copy', command=self._copy_selected).pack(side='left')
        tk.Button(btn_frame, text='Load', command=self._load_selected).pack(side='left', padx=(4, 0))
        tk.Button(btn_frame, text='Parse & Load', command=self._parse_load_selected).pack(side='left', padx=(4, 0))
        tk.Button(btn_frame, text='Clear', command=self._clear_captured).pack(side='left', padx=(4, 0))
        self.captured_list.bind('<Double-1>', lambda e: self._load_selected())

        columns = ('username', 'figure', 'sex', 'motto', 'chat_id', 'trade_id', 'entity_id', 'token_hex')
        self.tree = ttk.Treeview(self.frame, columns=columns, show='headings')
        for col in columns:
            self.tree.heading(col, text=col.capitalize())
            self.tree.column(col, width=120, anchor='w')

        vsb = ttk.Scrollbar(self.frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side='right', fill='y')
        self.tree.pack(fill='both', expand=True, side='left')

    def _on_request_users(self, cb):
        try:
            if cb:
                cb()
        except Exception:
            pass

    def _on_inject_hex(self):
        txt = self.sample_entry.get().strip()
        if not txt:
            messagebox.showinfo('Inject Hex', 'Paste hex bytes into the box first')
            return
        # strip non-hex characters (spaces, separators)
        hex_only = re.sub(r'[^0-9a-fA-F]', '', txt)
        try:
            data = bytes.fromhex(hex_only)
        except Exception as e:
            messagebox.showerror('Invalid Hex', f'Could not decode hex: {e}')
            return
        users, used, note = self._try_parse_data(data)
        if users is None:
            messagebox.showerror('Parse Error', 'No users parsed from the provided hex')
            return

        # If we had to trim/normalize data, update the entry so user sees what was used
        if used is not None and used != data:
            try:
                self.sample_entry.delete(0, 'end')
                self.sample_entry.insert(0, used.hex())
            except Exception:
                pass

        try:
            self.update_users(users)
        except Exception:
            pass

    def add_captured_packet(self, payload: bytes):
        hex_str = payload.hex()
        try:
            self.parent.after(0, lambda: self._add_captured_hex(hex_str))
        except Exception:
            self._add_captured_hex(hex_str)

    def _add_captured_hex(self, hex_str: str):
        try:
            self.captured_list.insert(0, hex_str)
            # keep recent 50
            if self.captured_list.size() > 50:
                self.captured_list.delete(50, 'end')
        except Exception:
            pass

    def _copy_selected(self):
        sel = self.captured_list.curselection()
        if not sel:
            messagebox.showinfo('Copy', 'Select a captured packet first')
            return
        hex_str = self.captured_list.get(sel[0])
        try:
            self.parent.clipboard_clear()
            self.parent.clipboard_append(hex_str)
            messagebox.showinfo('Copy', 'Hex copied to clipboard')
        except Exception as e:
            messagebox.showerror('Copy Error', str(e))

    def _load_selected(self):
        sel = self.captured_list.curselection()
        if not sel:
            messagebox.showinfo('Load', 'Select a captured packet first')
            return
        hex_str = self.captured_list.get(sel[0])
        try:
            self.sample_entry.delete(0, 'end')
            self.sample_entry.insert(0, hex_str)
        except Exception as e:
            messagebox.showerror('Load Error', str(e))

    def _parse_load_selected(self):
        sel = self.captured_list.curselection()
        if not sel:
            messagebox.showinfo('Parse & Load', 'Select a captured packet first')
            return
        hex_str = self.captured_list.get(sel[0])
        try:
            data = bytes.fromhex(hex_str)
        except Exception as e:
            messagebox.showerror('Parse Error', f'Invalid hex: {e}')
            return

        users, used, note = self._try_parse_data(data)
        if users is None:
            messagebox.showerror('Parse Error', 'No users parsed from the selected packet')
            return

        # reflect normalized payload if different
        if used is not None and used != data:
            try:
                # load normalized into sample entry for inspection
                self.sample_entry.delete(0, 'end')
                self.sample_entry.insert(0, used.hex())
            except Exception:
                pass
        try:
            self.update_users(users)
        except Exception as e:
            messagebox.showerror('Parse Error', str(e))

    def _try_parse_data(self, data: bytes):
        """Try multiple strategies to parse USERS payload from arbitrary packet bytes.

        Returns tuple (users_or_None, used_bytes_or_None, note_str).
        """
        try:
            from partials.scripts.users_tracker import parse_users28
        except Exception:
            return None, None, 'parser unavailable'

        # 1) try as-is
        try:
            users = parse_users28(data)
            if users:
                return users, data, 'as-is'
        except Exception:
            pass

        # 2) try trimming a 6-byte header (common in some loggers)
        if len(data) > 6:
            try:
                users = parse_users28(data[6:])
                if users:
                    return users, data[6:], 'trimmed-6'
            except Exception:
                pass

        # 3) search for known figure prefixes and try parsing from nearest separator
        fig_patterns = [b'hd-', b'hr-', b'ch-', b'lg-', b'sh-', b'ea-', b'ha-', b'fa-', b'ca-', b'wa-']
        for p in fig_patterns:
            idx = data.find(p)
            if idx != -1:
                # try starting at the pattern
                try:
                    users = parse_users28(data[idx:])
                    if users:
                        return users, data[idx:], f'from-{p.decode()}'
                except Exception:
                    pass
                # try to include a preceding byte (maybe a separator)
                if idx > 0:
                    try:
                        users = parse_users28(data[idx-1:])
                        if users:
                            return users, data[idx-1:], f'from-{p.decode()}-back1'
                    except Exception:
                        pass

        # 4) sliding-window trim (try offsets 1..16)
        max_try = min(32, len(data))
        for off in range(1, max_try):
            try:
                users = parse_users28(data[off:])
                if users:
                    return users, data[off:], f'trimmed-{off}'
            except Exception:
                pass

        return None, None, 'no-match'

    def _clear_captured(self):
        try:
            self.captured_list.delete(0, 'end')
        except Exception:
            pass

    def update_users(self, users: List[Dict[str, object]]):
        try:
            self.parent.after(0, lambda: self._apply_update(users))
        except Exception:
            self._apply_update(users)

    def _apply_update(self, users: List[Dict[str, object]]):
        self.tree.delete(*self.tree.get_children())
        for u in users:
            username = u.get('username', '') or ''
            figure = u.get('figure', '') or ''
            sex = u.get('sex', '') or ''
            motto = u.get('motto', '') or ''
            chat_id = str(u.get('chat_id')) if u.get('chat_id') is not None else ''
            trade_id = str(u.get('trade_id')) if u.get('trade_id') is not None else ''
            entity_id = u.get('entity_id', '') or ''
            token_hex = u.get('token_hex', '') or ''
            self.tree.insert('', 'end', values=(username, figure, sex, motto, chat_id, trade_id, entity_id, token_hex))
