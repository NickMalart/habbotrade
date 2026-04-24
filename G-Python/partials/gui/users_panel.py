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
        try:
            from partials.scripts.users_tracker import parse_users28
            users = parse_users28(data)
        except Exception as e:
            messagebox.showerror('Parse Error', str(e))
            return

        # Apply update on UI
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
        try:
            from partials.scripts.users_tracker import parse_users28
            users = parse_users28(data)
            self.update_users(users)
        except Exception as e:
            messagebox.showerror('Parse Error', str(e))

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
