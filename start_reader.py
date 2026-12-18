from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox
from paperstudio.shelf import published
from paperstudio.bridge import key_path,launch

def main():
    papers=published()
    win=tk.Tk();win.title("论文问读");win.geometry("660x185")
    if not papers:
        messagebox.showinfo("论文问读","尚无已发布的论文。");win.destroy();return
    win.columnconfigure(0,weight=1);ttk.Label(win,text="选择论文",font=("Microsoft YaHei",14)).grid(row=0,column=0,padx=20,pady=(20,5),sticky="w")
    sel=ttk.Combobox(win,state="readonly",values=[p["title_zh"] for p,_ in papers]);sel.current(0);sel.grid(row=1,column=0,padx=20,pady=4,sticky="ew")
    choice=[]
    def open_one():
        choice.append(papers[sel.current()][1]/"reader.html");win.destroy()
    ttk.Button(win,text="打开问读",command=open_one).grid(row=2,column=0,padx=20,pady=14,sticky="e")
    win.mainloop()
    if choice:launch(key_path(),choice[0])

if __name__=="__main__":main()
