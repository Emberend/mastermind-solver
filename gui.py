#!/usr/bin/env python3
"""Mastermind 求解器的本地图形界面。"""
import math
import queue
import sys
import threading
import tkinter as tk
from tkinter import font, messagebox, ttk

import solver


class Session:
    def __init__(self, m, labels, only_a):
        if not 1 <= m <= 16 or not 1 <= len(labels) <= 12:
            raise ValueError('内容种类数须为 1 至 16，位置须有 1 至 12 个（用空格分隔）。')
        self.m, self.labels, self.only_a = m, tuple(labels), only_a
        self.n = len(labels)
        self.groups = solver.parse_groups(labels, self.n)
        count = math.prod(math.comb(m + len(g) - 1, len(g)) for g in self.groups)
        if count > 16384:
            raise ValueError(f'这个配方有 {count:,} 个候选，超过图形版上限 16,384。请核对位置分组和内容种类数。')
        self.all = self.remaining = solver.build_candidates(m, self.groups)
        self.history = []

    def recommend(self):
        if len(self.remaining) == 1:
            return self.remaining[0]
        if not self.history:
            guess = solver.get_first_guess(self.m, self.n, self.groups, self.all, self.only_a)
            return guess if guess in self.all else self.all[0]
        return solver.find_next_guess(self.remaining, self.all, self.groups, self.only_a)

    def submit(self, guess, a, b=None):
        if len(guess) != self.n or not all(0 <= v < self.m for v in guess):
            raise ValueError('摆法中的编号不合法。')
        if not 0 <= a <= self.n or (not self.only_a and (b is None or not 0 <= b <= self.n - a)):
            raise ValueError('斑点数不合法：数量不能为负，合计不能超过材料数。')
        left = [c for c in self.remaining if solver.feedback_matches(c, guess, self.groups, a, b, self.only_a)]
        if not left:
            raise ValueError('这组摆法和反馈与候选矛盾，本轮未计入。请核对摆法、反馈或撤销上一轮。')
        self.history.append((tuple(guess), a, None if self.only_a else b, self.remaining))
        self.remaining = left

    def undo(self):
        guess, a, b, self.remaining = self.history.pop()
        return guess, a, b


PAPER, INK, MUTED = '#fcfcfa', '#202b2a', '#51615d'
GREEN, PALE, LINE = '#126050', '#e1f1ea', '#d7e1db'
SOFT, ERROR = '#edf1ee', '#9c3226'
# 编号始终以数字显示，颜色只作辅助。
SWATCHES = [('#eee7fa', '#563b82'), ('#fae5d0', '#804422'), ('#dceee7', '#1a5e4d'),
            ('#dce9fa', '#335581'), ('#f5e0e5', '#823d56'), ('#eeeabd', '#655c16'),
            ('#e2e6f5', '#424e80'), ('#e3edd1', '#475c21')]


class Window:
    def __init__(self, root):
        self.root = root
        self.session = None
        self.busy = self.won = False
        self.guess = ()
        self.a = self.b = 0
        self.m = tk.StringVar(root, '4')
        self.n = tk.StringVar(root, '4')
        self.labels = tk.StringVar(root, 'a a b c')
        self.pattern = tk.StringVar(root, 'distinct')
        self.mode = tk.StringVar(root, 'AB')
        self.status = tk.StringVar(root)
        self.notice = tk.StringVar(root)
        root.title('Mastermind 求解器')
        root.geometry(f'760x{min(660, root.winfo_screenheight()-100)}')
        root.minsize(540, 420)
        root.configure(bg=PAPER)
        families = set(font.families(root))
        self.family = next((f for f in ('Noto Sans CJK SC', 'WenQuanYi Zen Hei', 'Microsoft YaHei') if f in families), font.nametofont('TkDefaultFont').actual('family'))
        root.option_add('*Font', self.face(10))
        style = ttk.Style(root)
        style.theme_use('clam')
        style.configure('Choice.Toolbutton', background=SOFT, foreground=INK, borderwidth=0, relief='flat',
                        padding=(12, 5), font=self.face(10))
        style.map('Choice.Toolbutton', background=[('selected', GREEN), ('active', LINE)],
                  foreground=[('selected', 'white')], relief=[('selected', 'flat')])
        style.configure('Treeview', background=PAPER, fieldbackground=PAPER, foreground=INK, borderwidth=0, rowheight=28, font=self.face(10))
        style.configure('Treeview.Heading', background=SOFT, foreground=MUTED, relief='flat', borderwidth=0, font=self.face(9))
        style.map('Treeview', background=[('selected', PALE)], foreground=[('selected', GREEN)])
        header = tk.Frame(root, bg='white', padx=22, pady=12)
        header.pack(fill='x')
        mark = tk.Canvas(header, width=34, height=34, bg='white', highlightthickness=0)
        mark.pack(side='left', padx=(0, 10))
        for x,y,c in [(1,1,GREEN),(18,1,'#b77b46'),(1,18,'#87a99b'),(18,18,'#32413d')]:
            mark.create_polygon(x+7,y,x+14,y+7,x+7,y+14,x,y+7,fill=c)
        self.label(header,'Mastermind 求解器',16,bold=True).pack(side='left')
        self.label(header,'',10,color=GREEN,variable=self.status).pack(side='right')
        tk.Frame(root, bg=LINE, height=1).pack(fill='x')
        viewport = tk.Frame(root, bg=PAPER)
        viewport.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(viewport, bd=0, highlightthickness=0, bg=PAPER)
        self.scroll = ttk.Scrollbar(viewport, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.canvas.pack(side='left', fill='both', expand=True)
        self.page = tk.Frame(self.canvas, bg=PAPER, padx=24, pady=16)
        self.page_id = self.canvas.create_window(0,0,window=self.page,anchor='nw')
        self.canvas.bind('<Configure>', self.fit)
        self.page.bind('<Configure>', self.fit)
        for event in ('<Button-4>', '<Button-5>', '<MouseWheel>'):
            root.bind(event, self.wheel, add='+')
        self.show_setup()

    def face(self, size, bold=False):
        return (self.family, size, 'bold' if bold else 'normal')

    def label(self, parent, text, size=10, *, color=INK, bold=False, variable=None, **kw):
        return tk.Label(parent, text=text, textvariable=variable, bg=parent['bg'], fg=color,
                        font=self.face(size,bold), bd=0, anchor='w', **kw)

    def row(self, parent=None, pady=0):
        parent = parent or self.page
        frame = tk.Frame(parent,bg=parent['bg'])
        frame.pack(fill='x',pady=pady)
        return frame

    def button(self, parent, text, action, primary=False, **kw):
        return tk.Button(parent, text=text, command=action, bg=GREEN if primary else SOFT,
                         fg='white' if primary else INK, activebackground='#104e42' if primary else LINE,
                         activeforeground='white' if primary else INK, relief='flat', overrelief='flat',
                         highlightcolor='#477dba', highlightthickness=1, highlightbackground=parent['bg'],
                         bd=0, padx=11, pady=4, cursor='hand2', font=self.face(10,primary), **kw)

    def fit(self, _event=None):
        self.canvas.itemconfigure(self.page_id, width=self.canvas.winfo_width())
        h = self.page.winfo_reqheight()
        self.canvas.configure(scrollregion=(0,0,self.canvas.winfo_width(),h))
        if h > self.canvas.winfo_height() and not self.scroll.winfo_manager():
            self.scroll.pack(side='right',fill='y')
        elif h <= self.canvas.winfo_height() and self.scroll.winfo_manager():
            self.scroll.pack_forget(); self.canvas.yview_moveto(0)

    def wheel(self, e):
        if self.scroll.winfo_manager() and e.widget.winfo_class() != 'Treeview':
            delta = -1 if getattr(e,'num',0)==4 or getattr(e,'delta',0)>0 else 1
            self.canvas.yview_scroll(delta*2,'units')

    def clear(self):
        for child in self.page.winfo_children(): child.destroy()
        self.canvas.yview_moveto(0)
        self.notice.set('')

    def message_area(self):
        self.message = self.label(self.page,'',10,color=ERROR,variable=self.notice,justify='left',wraplength=470)
        self.message.pack(anchor='w')

    def tell(self, text, error=False):
        self.message.configure(fg=ERROR if error else GREEN)
        self.notice.set(text)

    def choices(self, parent, var, options, action=None):
        for text, value in options:
            ttk.Radiobutton(parent, text=text, value=value, variable=var, command=action,
                            style='Choice.Toolbutton', cursor='hand2').pack(side='left', padx=(0,3))

    def show_setup(self):
        self.clear(); self.status.set('配方设置')
        self.label(self.page,'设置配方',18,bold=True).pack(anchor='w',pady=(0,12))
        nums = self.row(pady=(0,12))
        self.label(nums,'内容种类').grid(row=0,column=0,sticky='w')
        self.label(nums,'位置数量').grid(row=0,column=1,sticky='w')
        for i,(v,limit) in enumerate(((self.m,16),(self.n,12))):
            box = ttk.Spinbox(nums,from_=1,to=limit,textvariable=v,width=7,font=self.face(12))
            box.grid(row=1,column=i,sticky='w',padx=(0,30),pady=(3,0))
            if i: self.n_box = box
        self.label(self.page,'位置分组',11,bold=True).pack(anchor='w')
        self.choices(self.row(pady=(4,6)),self.pattern,[('全不同','distinct'),('全相同','same'),('自定义','custom')],self.pattern_changed)
        self.custom_row = tk.Frame(self.page,bg=PAPER)
        self.label(self.custom_row,'按位置顺序填写，同一分组用同一名称').pack(anchor='w')
        entry = ttk.Entry(self.custom_row,textvariable=self.labels,font=self.face(11)); entry.pack(fill='x',pady=(4,6))
        self.mode_title = self.label(self.page,'反馈模式',11,bold=True)
        self.mode_title.pack(anchor='w',pady=(8,0))
        self.choices(self.row(pady=(4,12)),self.mode,[('完整 A / B','AB'),('仅 A','A')])
        self.start_btn = self.button(self.row(),'开始求解',self.start,True); self.start_btn.pack(side='left')
        self.message_area()
        self.pattern_changed()

    def pattern_changed(self):
        custom = self.pattern.get()=='custom'
        if custom:
            self.custom_row.pack(fill='x',before=self.mode_title)
            self.n_box.configure(state='disabled',textvariable=self.custom_count)
        else:
            self.custom_row.pack_forget(); self.n_box.configure(state='normal',textvariable=self.n)

    @property
    def custom_count(self):
        if not hasattr(self,'_custom_count'):
            self._custom_count = tk.StringVar(self.root)
            self.labels.trace_add('write',lambda *_: self._custom_count.set(str(len(self.labels.get().split()))))
        self._custom_count.set(str(len(self.labels.get().split())))
        return self._custom_count

    def start(self):
        try:
            if self.pattern.get()=='custom':
                labels = self.labels.get().split()
            else:
                n = int(self.n.get())
                if not 1 <= n <= 12: raise ValueError('位置数量须为 1 至 12。')
                labels = [('a' if self.pattern.get()=='same' else chr(97+i)) for i in range(n)]
            self.session = Session(int(self.m.get()),labels,self.mode.get()=='A')
        except ValueError as exc:
            self.tell('内容种类数和位置数量须为整数。' if 'invalid literal' in str(exc) else str(exc),True); return
        self.won = False
        self.recommend()

    def new_recipe(self):
        if not self.won and self.session.history and not messagebox.askyesno('更换配方','结束本局并清空本局记录？',parent=self.root): return
        self.session = None; self.busy = self.won = False
        self.show_setup()

    def recommend(self):
        session = self.session
        self.busy = True; self.was_edited = False
        self.guess = (); self.a = self.b = 0
        self.show_round()
        result = queue.SimpleQueue()
        def work():
            try: result.put((session.recommend(),''))
            except Exception as exc: result.put((session.remaining[0],f'已改用一个有效候选：{exc}'))
        def receive():
            if self.session is not session: return
            try: guess, error = result.get_nowait()
            except queue.Empty:
                self.root.after(40,receive); return
            self.busy = False; self.guess = tuple(guess)
            self.show_round()
            if error: self.tell(error,True)
        threading.Thread(target=work,daemon=True).start()
        self.root.after(15,receive)

    def show_round(self):
        self.clear()
        s = self.session
        self.status.set(f'已完成  ·  {len(s.history)} 轮' if self.won else f'剩余候选  {len(s.remaining):,}')
        info = self.row()
        mode = '仅 A' if s.only_a else '完整 A/B'
        self.label(info,f'{s.m} 种内容   /   {s.n} 个位置   /   {mode}',color=MUTED).pack(side='left')
        self.button(info,'新配方',self.new_recipe).pack(side='right')
        title = self.row(pady=(9,5))
        name = ('最终答案' if self.won else '正在推演' if self.busy else '实际摆法' if self.was_edited
                else '唯一候选 · 待验证' if len(s.remaining)==1 else '推荐摆法')
        self.title_label = self.label(title,name,17,bold=True)
        self.title_label.pack(side='left')
        if not self.won: self.label(title,f'第 {len(s.history)+1} 轮',color=MUTED).pack(side='left',padx=10)
        if self.guess: self.button(title,'复制摆法',self.copy).pack(side='right')
        self.board = self.row(pady=(0,6)); self.tiles = []
        if self.busy:
            self.label(self.board,'正在计算推荐摆法…',color=MUTED).pack(anchor='w',pady=10)
        else:
            self.draw_tiles()
        if not self.won and not self.busy:
            self.scores = {}
            for kind, title_text in [('A','A'),('B','B')]:
                if kind=='B' and s.only_a: continue
                row = self.row(pady=2)
                self.label(row,title_text,bold=True,width=7).grid(row=0,column=0,sticky='w')
                for v in range(s.n+1):
                    btn = self.button(row,str(v),lambda k=kind,i=v:self.score(k,i),width=2)
                    btn.configure(padx=2,pady=2)
                    btn.grid(row=v//8,column=1+v%8,padx=(0,3),pady=1)
                    self.scores[kind,v] = btn
            self.paint_scores()
        actions = self.row(pady=(6,0))
        if not self.won and not self.busy:
            self.button(actions,'提交反馈',self.submit,True).pack(side='left')
            self.button(actions,'已猜中',lambda:self.submit(True)).pack(side='left',padx=6)
        if self.won:
            self.label(actions,f'{len(s.history)} 轮完成   ·   {len(s.all):,} 个候选缩至 1 个',color=GREEN,bold=True).pack(side='left')
        if s.history and not self.busy: self.button(actions,'撤销上一轮',self.undo).pack(side='right')
        self.message_area()
        if s.history: self.history_table()

    def draw_tiles(self):
        s = self.session
        for col in range(min(s.n,6)): self.board.columnconfigure(col,weight=1,uniform='tile')
        for i,(value,label) in enumerate(zip(self.guess,s.labels)):
            bg,fg = SWATCHES[value%len(SWATCHES)]
            frame = tk.Frame(self.board,bg=bg,padx=6,pady=4)
            frame.grid(row=i//6,column=i%6,sticky='nsew',padx=(0,5),pady=(0,4))
            self.label(frame,f'{i+1:02d} · {label}',9,color=fg,wraplength=70,justify='left').pack(anchor='w')
            opts = dict(text=str(value),bg=bg,fg=fg,font=self.face(23,True),bd=0,padx=2,pady=0)
            if self.won:
                number = tk.Label(frame,**opts)
            else:
                number = tk.Menubutton(frame,**opts,activebackground=bg,activeforeground=fg,relief='flat',
                                       direction='below',cursor='hand2',takefocus=True,indicatoron=True,anchor='w')
                menu = tk.Menu(number,tearoff=False,font=self.face(11))
                for v in range(s.m):
                    menu.add_command(label=str(v),command=lambda idx=i,x=v:self.change(idx,x),columnbreak=(v==8))
                number.configure(menu=menu)
            number.pack(fill='x'); self.tiles.append(number)

    def change(self, i, value):
        self.guess = (*self.guess[:i], value, *self.guess[i+1:])
        for child in self.board.winfo_children(): child.destroy()
        self.tiles.clear(); self.draw_tiles()
        self.was_edited = True
        self.title_label.configure(text='实际摆法'); self.tell('已改为实际摆法。')

    def copy(self):
        self.root.clipboard_clear(); self.root.clipboard_append(solver.format_guess(self.guess)); self.tell('摆法已复制。')

    def score(self, kind, v):
        if kind=='A': self.a=v
        else: self.b=v
        reset = self.a+self.b>self.session.n
        if reset: self.b=0
        self.paint_scores(); self.tell('已将 B 清零：A 与 B 的和不能超过位置数量。' if reset else '')

    def paint_scores(self):
        for (k,v),btn in self.scores.items():
            selected = v==(self.a if k=='A' else self.b)
            bg = (GREEN if k=='A' else '#46546d') if selected else SOFT
            btn.configure(bg=bg,fg='white' if selected else INK,activebackground=bg,activeforeground='white' if selected else INK,
                          state='disabled' if k=='B' and self.a+v>self.session.n else 'normal',disabledforeground='#85918a')

    def submit(self, success=False):
        s = self.session
        a = s.n if success else self.a
        b = None if s.only_a else (0 if success else self.b)
        try: s.submit(self.guess,a,b)
        except ValueError as exc:
            self.tell(str(exc),True); return
        if a==s.n:
            self.won=True; self.show_round()
        else: self.recommend()

    def undo(self):
        self.guess,self.a,b = self.session.undo(); self.b = b or 0
        self.won=False; self.was_edited=True
        self.show_round(); self.tell('已撤销，可更正这一轮的摆法和反馈。')

    def history_table(self):
        s = self.session
        tk.Frame(self.page,bg=LINE,height=1).pack(fill='x',pady=(4,8))
        self.label(self.page,'猜测记录',12,bold=True).pack(anchor='w',pady=(0,5))
        log = self.row()
        keys = [('round','轮次',52),('guess','实际摆法',172),('a','A',64)]
        if not s.only_a: keys.append(('b','B',64))
        keys.append(('left','剩余候选',82))
        rows = len(s.history)
        self.table = ttk.Treeview(log,columns=[k for k,t,w in keys],show='headings',height=min(5,rows))
        for k,t,w in keys:
            self.table.heading(k,text=t); self.table.column(k,width=w,minwidth=36,stretch=k=='guess',anchor='center')
        self.table.tag_configure('alt',background='#f3f6f3')
        self.table.tag_configure('won',background=PALE,foreground=GREEN)
        for i,(g,a,b,_) in enumerate(s.history):
            left = len(s.history[i+1][3]) if i+1<rows else len(s.remaining)
            values = [i+1, solver.format_guess(g), a] + ([] if s.only_a else [b]) + [f'{left:,}']
            last = self.table.insert('','end',values=values,tags=('won' if a==s.n else ('alt' if i%2 else 'plain'),))
        if rows>5:
            bar = ttk.Scrollbar(log,orient='vertical',command=self.table.yview)
            self.table.configure(yscrollcommand=bar.set); bar.pack(side='right',fill='y')
        self.table.pack(fill='x',expand=True); self.table.see(last)


if __name__ == '__main__':
    # --windowed 打包后没有标准输出，print 会因 stdout 为 None 而报错
    if sys.stdout is None or sys.stderr is None:
        import io
        sink = io.StringIO()
        sys.stdout = sys.stdout or sink
        sys.stderr = sys.stderr or sink
    if sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    Window(root)
    root.mainloop()
