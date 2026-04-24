import tkinter as tk
from tkinter import ttk
from typing import List, Dict


class UsersPanel:
    def __init__(self, parent):
        self.parent = parent
        self.frame = tk.Frame(parent)
        self.frame.pack(fill='both', expand=True)

        columns = ('username', 'figure', 'sex', 'motto', 'chat_id', 'trade_id')
        self.tree = ttk.Treeview(self.frame, columns=columns, show='headings')
        for col in columns:
            self.tree.heading(col, text=col.capitalize())
            self.tree.column(col, width=120, anchor='w')

        vsb = ttk.Scrollbar(self.frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side='right', fill='y')
        self.tree.pack(fill='both', expand=True, side='left')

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
            self.tree.insert('', 'end', values=(username, figure, sex, motto, chat_id, trade_id))
