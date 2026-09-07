"""坐标设置窗口与全屏框选工具。坐标均使用屏幕物理像素。"""
import ctypes
import tkinter as tk
from tkinter import messagebox, ttk


# 配置键、界面名称、运行时坐标变量、默认坐标。
COORDINATE_FIELDS = (
    ('MAIN_ZONE', '主界面 · 倒计时识别区域', 'MAIN_ZONE_REGION', (1562, 874, 1725, 898)),
    ('CONFIRM_ZONE', '确认界面 · 倒计时识别区域', 'CONFIRM_ZONE_REGION', (1160, 635, 1304, 660)),
    ('RESULT_ZONE', '购买结果 · 文字识别区域', 'RESULT_REGION', (742, 147, 1174, 189)),
    ('MOVE1_POS', '主界面 · 购买按钮', 'ENTER_POS', (1639, 937)),
    ('MOVE2_POS', '确认界面 · 确认付款按钮', 'CONFIRM_POS', (1235, 706)),
    ('REFRESH_POS', '主界面 · 刷新按钮', 'REFRESH_POS_T', (1378, 178)),
    ('BACK_POS', '返回按钮', 'BACK_POS_T', (940, 940)),
)


def coordinate_variables(config):
    variables = {}
    screen = config.get('1920x1080', {})
    for key, _label, runtime_key, default in COORDINATE_FIELDS:
        value = list(screen.get(key, default))
        variables[key] = value
        if len(default) == 4:
            x1, y1, x2, y2 = value
            variables[runtime_key] = (x1, y1, x2 - x1, y2 - y1)
        else:
            variables[runtime_key] = tuple(value)
    return variables


def normalize_selection(start, end, is_region):
    if not is_region:
        return list(end)
    x1, x2 = sorted((start[0], end[0]))
    y1, y2 = sorted((start[1], end[1]))
    if x1 == x2 or y1 == y2:
        raise ValueError('请拖动鼠标选择有宽度和高度的区域。')
    return [x1, y1, x2, y2]


class ScreenSelector(tk.Toplevel):
    def __init__(self, parent, label, is_region, on_finish):
        super().__init__(parent)
        self.withdraw()
        self.is_region = is_region
        self.on_finish = on_finish
        self.start_point = None
        self.selection = None
        self.dragging = False
        self.finished = False
        user32 = ctypes.windll.user32
        self.left = user32.GetSystemMetrics(76)
        self.top = user32.GetSystemMetrics(77)
        width = user32.GetSystemMetrics(78)
        height = user32.GetSystemMetrics(79)
        self.overrideredirect(True)
        self.attributes('-topmost', True)
        self.attributes('-alpha', 0.45)
        self.geometry(f'{width}x{height}+0+0')
        self.canvas = tk.Canvas(self, bg='black', highlightthickness=0, cursor='crosshair')
        self.canvas.pack(fill=tk.BOTH, expand=True)
        hint = '拖动鼠标框选区域' if is_region else '单击按钮中心选取点击位置'
        # 提示固定在主屏幕左上角，多屏时也能看到。
        self.hint = self.canvas.create_text(
            24 - self.left, 24 - self.top, anchor='nw', fill='white',
            font=('Microsoft YaHei', 16), text=f'{label}\n{hint}；Enter 保存，Esc 取消')
        self.canvas.bind('<ButtonPress-1>', self.begin)
        self.canvas.bind('<B1-Motion>', self.move)
        self.canvas.bind('<ButtonRelease-1>', self.release)
        self.bind('<Return>', self.confirm)
        self.bind('<Escape>', lambda _event: self.finish(None))
        self.protocol('WM_DELETE_WINDOW', lambda: self.finish(None))
        self.deiconify()
        self.update_idletasks()
        # Win32 定位支持位于主屏幕左侧/上方的负坐标显示器。
        hwnd = user32.GetParent(self.winfo_id()) or self.winfo_id()
        user32.SetWindowPos(hwnd, -1, self.left, self.top, width, height, 0x0040)
        self.grab_set()
        self.focus_force()

    def point(self, event):
        return (event.x + self.left, event.y + self.top)

    def begin(self, event):
        self.start_point = self.point(event)
        self.selection = None
        self.dragging = True
        self.draw(event)

    def move(self, event):
        if self.dragging:
            self.draw(event)

    def release(self, event):
        if self.dragging:
            self.draw(event)
            self.dragging = False

    def draw(self, event):
        end = self.point(event)
        self.canvas.delete('selection')
        try:
            self.selection = normalize_selection(self.start_point, end, self.is_region)
        except ValueError:
            self.selection = None
        if self.is_region:
            self.canvas.create_rectangle(
                self.start_point[0] - self.left, self.start_point[1] - self.top,
                event.x, event.y, outline='#00ff99', width=3, tags='selection')
        else:
            self.canvas.create_oval(event.x - 6, event.y - 6, event.x + 6, event.y + 6,
                                    outline='#00ff99', width=2, tags='selection')
            self.canvas.create_line(event.x - 18, event.y, event.x + 18, event.y,
                                    fill='#00ff99', tags='selection')
            self.canvas.create_line(event.x, event.y - 18, event.x, event.y + 18,
                                    fill='#00ff99', tags='selection')
        self.canvas.itemconfigure(self.hint, text=(
            f'当前坐标：{self.selection or "请拖动鼠标选择有效区域"}\n'
            '可以重新选择；Enter 保存，Esc 取消'))

    def confirm(self, _event=None):
        if self.selection is None or self.dragging:
            self.bell()
            return 'break'
        self.finish(self.selection)
        return 'break'

    def finish(self, selection):
        if self.finished:
            return 'break'
        self.finished = True
        self.grab_release()
        self.destroy()
        self.on_finish(selection)
        return 'break'


class CoordinateSettings(tk.Toplevel):
    def __init__(self, root, get_values, save_value, on_close):
        super().__init__(root)
        self.root = root
        self.get_values = get_values
        self.save_value = save_value
        self.on_close = on_close
        self.title('坐标设置')
        self.resizable(False, False)
        self.attributes('-topmost', True)
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.bind('<Escape>', lambda _event: self.close())
        ttk.Label(self, text='选择要修改的项目，再点击“屏幕选取”。', padding=12).pack(anchor='w')
        self.table = ttk.Treeview(self, columns=('key', 'value'), show='tree headings',
                                  height=len(COORDINATE_FIELDS), selectmode='browse')
        self.table.heading('#0', text='项目')
        self.table.heading('key', text='变量名')
        self.table.heading('value', text='当前坐标')
        self.table.column('#0', width=240)
        self.table.column('key', width=150)
        self.table.column('value', width=230)
        self.table.pack(padx=12)
        for key, label, _runtime_key, _default in COORDINATE_FIELDS:
            self.table.insert('', 'end', iid=key, text=label)
        self.refresh()
        self.table.selection_set(COORDINATE_FIELDS[0][0])
        ttk.Label(self, text='识别区域：拖框；按钮坐标：点选。Enter 保存，Esc 取消。',
                  padding=12).pack(anchor='w')
        ttk.Button(self, text='屏幕选取', command=self.select_on_screen).pack(pady=(0, 12))
        self.grab_set()
        self.focus_force()

    def refresh(self):
        values = self.get_values()
        for key, _label, _runtime_key, _default in COORDINATE_FIELDS:
            self.table.item(key, values=(key, str(values[key])))

    def select_on_screen(self):
        selected = self.table.selection()
        if not selected:
            return
        key = selected[0]
        field = next(field for field in COORDINATE_FIELDS if field[0] == key)
        self.grab_release()
        self.withdraw()
        self.root.withdraw()

        def finished(selection):
            self.root.deiconify()
            self.deiconify()
            self.lift()
            self.grab_set()
            self.focus_force()
            if selection is not None:
                try:
                    self.save_value(key, selection)
                except Exception as error:
                    messagebox.showerror('保存失败', f'坐标未保存：{error}', parent=self)
                self.refresh()

        def open_selector():
            try:
                ScreenSelector(self, field[1], len(field[3]) == 4, finished)
            except Exception as error:
                # 初始化失败时也恢复主窗口，避免程序留在隐藏状态。
                for child in self.winfo_children():
                    if isinstance(child, ScreenSelector):
                        child.destroy()
                finished(None)
                messagebox.showerror('无法选取', str(error), parent=self)

        self.after(200, open_selector)

    def close(self):
        self.grab_release()
        self.destroy()
        self.on_close()
        return 'break'
