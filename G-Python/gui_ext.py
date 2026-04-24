import sys
import threading
import queue
import time
import tkinter as tk
from tkinter.scrolledtext import ScrolledText
from tkinter import messagebox
from datetime import datetime

from g_python.gextension import Extension
from g_python.hpacket import HPacket
from g_python.hmessage import Direction
from g_python.htools import Inventory


class PacketConsole:
    def __init__(self, parent):
        self.parent = parent
        self.text = ScrolledText(parent, bg='black', fg='white', insertbackground='white', font=('Consolas', 10))
        self.text.pack(fill='both', expand=True)
        toolbar = tk.Frame(parent)
        toolbar.pack(fill='x')
        tk.Button(toolbar, text='Clear', command=self.clear).pack(side='left')
        self.pause_btn = tk.Button(toolbar, text='Pause', command=self.toggle_pause)
        self.pause_btn.pack(side='left')
        tk.Button(toolbar, text='Save', command=self.save).pack(side='left')
        self.filter_client_var = tk.IntVar(value=1)
        self.filter_server_var = tk.IntVar(value=1)
        tk.Checkbutton(toolbar, text='ToClient', variable=self.filter_client_var, command=self.update_filters).pack(side='left')
        tk.Checkbutton(toolbar, text='ToServer', variable=self.filter_server_var, command=self.update_filters).pack(side='left')
        self.text.bind('<Double-1>', self.on_double_click)
        self.queue = queue.Queue()
        self.log_items = []
        self.paused = False
        self.show_to_client = True
        self.show_to_server = True
        parent.after(100, self.process_queue)

    def append(self, entry):
        self.log_items.append(entry)
        if self.paused:
            return
        if entry['direction'] == Direction.TO_CLIENT and not self.show_to_client:
            return
        if entry['direction'] == Direction.TO_SERVER and not self.show_to_server:
            return
        ts = entry['time'].strftime('%H:%M:%S')
        direction = 'TO_CLIENT' if entry['direction'] == Direction.TO_CLIENT else 'TO_SERVER'
        line = f"[{ts}] {direction} id={entry.get('id')} {entry['text']}\n"
        self.text.configure(state='normal')
        tag = 'in' if entry['direction'] == Direction.TO_CLIENT else 'out'
        if tag not in self.text.tag_names():
            color = '#8f8' if entry['direction'] == Direction.TO_CLIENT else '#8af'
            self.text.tag_config(tag, foreground=color)
        self.text.insert('end', line, tag)
        self.text.see('end')
        self.text.configure(state='disabled')

    def process_queue(self):
        try:
            while True:
                item = self.queue.get_nowait()
                self.append(item)
        except queue.Empty:
            pass
        self.parent.after(100, self.process_queue)

    def clear(self):
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        self.text.configure(state='disabled')
        self.log_items.clear()

    def toggle_pause(self):
        self.paused = not self.paused
        self.pause_btn.configure(text='Resume' if self.paused else 'Pause')

    def save(self):
        fname = f"packetlog_{int(time.time())}.txt"
        with open(fname, 'w', encoding='utf-8') as f:
            for e in self.log_items:
                f.write(f"[{e['time'].isoformat()}] {e['direction']} {e.get('id')} {e['text']}\n")
        messagebox.showinfo("Saved", f"Saved to {fname}")

    def update_filters(self):
        self.show_to_client = bool(self.filter_client_var.get())
        self.show_to_server = bool(self.filter_server_var.get())
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        for entry in self.log_items:
            if entry['direction'] == Direction.TO_CLIENT and not self.show_to_client:
                continue
            if entry['direction'] == Direction.TO_SERVER and not self.show_to_server:
                continue
            ts = entry['time'].strftime('%H:%M:%S')
            direction = 'TO_CLIENT' if entry['direction'] == Direction.TO_CLIENT else 'TO_SERVER'
            line = f"[{ts}] {direction} id={entry.get('id')} {entry['text']}\n"
            tag = 'in' if entry['direction'] == Direction.TO_CLIENT else 'out'
            self.text.insert('end', line, tag)
        self.text.see('end')
        self.text.configure(state='disabled')

    def on_double_click(self, evt):
        idx = self.text.index(f"@{evt.x},{evt.y}")
        ln = int(idx.split('.')[0])
        if 1 <= ln <= len(self.log_items):
            entry = self.log_items[ln - 1]
            popup = tk.Toplevel(self.parent)
            popup.title("Packet Detail")
            st = ScrolledText(popup, width=100, height=30)
            st.pack(fill='both', expand=True)
            st.insert('end', entry.get('detail') or entry['text'])
            st.configure(state='disabled')


class InventoryPanel:
    def __init__(self, parent):
        self.parent = parent
        self.frame = tk.Frame(parent)
        self.frame.pack(fill='both', expand=True)
        self.listbox = tk.Listbox(self.frame)
        self.listbox.pack(fill='both', expand=True)
        self.detail = ScrolledText(self.frame, height=10)
        self.detail.pack(fill='x', expand=False)
        self.queue = queue.Queue()
        self.items = []
        self.listbox.bind('<<ListboxSelect>>', self.on_select)
        self.frame.after(100, self.process_queue)

    def process_queue(self):
        try:
            while True:
                items = self.queue.get_nowait()
                self.items = list(items)
                self.listbox.delete(0, 'end')
                for item in self.items:
                    spec = getattr(item, 'special_type', None)
                    spec_name = spec.name if spec is not None else ''
                    display = f"{getattr(item, 'id', '')}  type:{getattr(item, 'type_id', '')}  cat:{getattr(item, 'category', '')}  {spec_name}"
                    self.listbox.insert('end', display)
        except queue.Empty:
            pass
        self.frame.after(100, self.process_queue)

    def on_select(self, evt):
        sel = self.listbox.curselection()
        if not sel:
            return
        item = self.items[sel[0]]
        lines = [
            f"id: {getattr(item, 'id', '')}",
            f"type_id: {getattr(item, 'type_id', '')}",
            f"special_type: {getattr(getattr(item, 'special_type', None), 'name', '')}",
            f"category: {getattr(item, 'category', '')}",
            f"is_floor_furni: {getattr(item, 'is_floor_furni', '')}",
            f"is_tradeable: {getattr(item, 'is_tradeable', '')}",
            f"stuff: {getattr(item, 'stuff', '')}",
        ]
        if hasattr(item, 'slot_id'):
            lines.append(f"slot_id: {item.slot_id} extra: {getattr(item, 'extra', '')}")
        self.detail.configure(state='normal')
        self.detail.delete('1.0', 'end')
        self.detail.insert('end', '\n'.join(lines))
        self.detail.configure(state='disabled')


def start_extension(ext, console, inventory_panel):
    HPacket.default_extension = ext
    inventory = Inventory(ext)

    def handler(hmessage):
        try:
            pid = None
            try:
                pid = hmessage.packet.header_id() if not hmessage.packet.is_incomplete_packet() else hmessage.packet.incomplete_identifier
            except Exception:
                pass
            text = repr(hmessage.packet)
            console.queue.put({'time': datetime.now(), 'direction': hmessage.direction, 'text': text, 'id': pid, 'detail': text})
        except Exception as e:
            console.queue.put({'time': datetime.now(), 'direction': Direction.TO_CLIENT, 'text': f"ERROR in handler: {e}", 'id': None, 'detail': ''})

    ext.intercept(Direction.TO_CLIENT, handler, -1, 'async')
    ext.intercept(Direction.TO_SERVER, handler, -1, 'async')

    def on_conn_start():
        console.queue.put({'time': datetime.now(), 'direction': Direction.TO_CLIENT, 'text': f"Connected: {ext.connection_info}", 'id': None, 'detail': ''})
        try:
            inventory.request()
        except Exception as e:
            console.queue.put({'time': datetime.now(), 'direction': Direction.TO_CLIENT, 'text': f"Inventory request failed: {e}", 'id': None, 'detail': ''})

    ext.on_event('connection_start', on_conn_start)
    ext.on_event('connection_end', lambda: console.queue.put({'time': datetime.now(), 'direction': Direction.TO_CLIENT, 'text': "Disconnected", 'id': None, 'detail': ''}))
    ext.on_event('init', lambda: console.queue.put({'time': datetime.now(), 'direction': Direction.TO_CLIENT, 'text': 'Initialized', 'id': None, 'detail': ''}))

    def inv_loaded(items):
        inventory_panel.queue.put(items)
        console.queue.put({'time': datetime.now(), 'direction': Direction.TO_CLIENT, 'text': f"Inventory loaded ({len(items)})", 'id': None, 'detail': ''})

    inventory.on_inventory_load(inv_loaded)
    ext.start()


def main():
    root = tk.Tk()
    root.title("G-Python GUI")
    paned = tk.PanedWindow(root, orient=tk.HORIZONTAL)
    paned.pack(fill='both', expand=True)

    left_frame = tk.Frame(paned)
    right_frame = tk.Frame(paned)
    paned.add(left_frame)
    paned.add(right_frame)

    console = PacketConsole(left_frame)
    inventory_panel = InventoryPanel(right_frame)

    extension_info = {"title": "MyExt GUI", "description": "G-Python GUI", "version": "1.0", "author": "you"}
    ext = Extension(extension_info, sys.argv)
    t = threading.Thread(target=start_extension, args=(ext, console, inventory_panel), daemon=True)
    t.start()
    try:
        root.mainloop()
    finally:
        try:
            ext.stop()
        except Exception:
            pass


if __name__ == '__main__':
    main()