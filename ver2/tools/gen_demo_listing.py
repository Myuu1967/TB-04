#!/usr/bin/env python3
"""TB-04 ver2 展示用デモROMのアセンブリリスト（Word）を作る。

DEMO_BANKS（gen_test_rom.py）の16本を、バンクごとに
  番地・コード（2バイト）・ラベル・命令・コメント
の表にして 1 つの .docx に出す。コメントは sim/programs.py の行末コメント
（`# …`）をそのまま使う＝リストを直したいときはソースのコメントを直す。
コードは demo_rom.bin の実バイトと照合してから出す（食い違えば止まる）。

  python gen_demo_listing.py              … ../TB-04ver2_デモROMリスト.docx
  python gen_demo_listing.py --text       … 同じ内容を標準出力へ（確認用）

要 python-docx。
"""

import argparse
import inspect
import os
import sys
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'sim'))
sys.path.insert(0, HERE)

import asm  # noqa: E402

# Asm に命令を足したときの programs.py の行番号を記録する（コメントを拾うため）
_orig_add = asm.Asm._add


def _add_with_line(self, op, *args):
    line = None
    for fr in inspect.stack()[1:]:
        if fr.filename.endswith('programs.py'):
            line = fr.lineno
            break
    self.__dict__.setdefault('src', []).append(line)
    return _orig_add(self, op, *args)


asm.Asm._add = _add_with_line

import gen_test_rom as g  # noqa: E402
import programs           # noqa: E402

SRC = open(programs.__file__, encoding='utf-8').read().split('\n')
CLEAR_PORTS = (1, 2, 3)          # gen_test_rom.clear_out の既定


# ---------------------------------------------------------------------
def comment_of(line):
    """行末コメント（# の後ろ）。なければ ''。"""
    s = SRC[line - 1]
    i = s.find('#')
    return s[i + 1:].strip() if i >= 0 else ''


def header_comment(line):
    """line を含む for 文の見出し行にあるコメント（行番号, 文）。なければ (None, '')。"""
    ind = len(SRC[line - 1]) - len(SRC[line - 1].lstrip())
    for k in range(line - 1, 0, -1):
        s = SRC[k - 1]
        if not s.strip():
            continue
        kind = len(s) - len(s.lstrip())
        if kind < ind:
            if s.lstrip().startswith('for ') and '#' in s:
                return k, comment_of(k)
            return None, ''
    return None, ''


def lead_comments(line):
    """line の直前に並ぶコメントだけの行（# …）。[(行番号, 文)]"""
    out = []
    k = line - 1
    while k >= 1 and SRC[k - 1].strip().startswith('#'):
        out.insert(0, (k, SRC[k - 1].strip()[1:].strip()))
        k -= 1
    return out


def fmt(op, args):
    """命令をアセンブリ表記にする（分岐先はラベル名・番地は16進）。"""
    def a(x):
        return x if isinstance(x, str) else f'{x:02X}h'
    if op in ('NOP', 'RET', 'CLC', 'SEC', 'HALT'):
        return op
    if op == 'DATA':
        return f'DATA {args[0]:02X}h,{args[1]:02X}h'
    if op in ('MOV', 'CP', 'AND', 'OR', 'XOR', 'ADD', 'SUB'):
        return f'{op} R{args[0]},R{args[1]}'
    if op in ('MOVI', 'ADDI', 'SUBI'):
        return f'{op} R{args[0]},{args[1]}'
    if op in ('NOT', 'SHL', 'SHR', 'ROL', 'ROR', 'PUSH', 'POP'):
        return f'{op} R{args[0]}'
    if op == 'IN':
        return f'IN R{args[0]},{args[1]}'
    if op == 'OUT':
        return f'OUT {args[0]},R{args[1]}'
    if op == 'OUTI':
        return f'OUTI {args[0]},{args[1]}'
    if op == 'LD':
        return f'LD R{args[0]},[{a(args[1])}]'
    if op == 'ST':
        return f'ST [{a(args[0])}],R{args[1]}'
    if op == 'STI':
        return f'STI [{a(args[0])}],{args[1]}'
    return f'{op} {a(args[0])}'          # JMP/Jcc/CALL


def bank_listing(idx):
    """バンク idx の (見出し, 説明文, 行リスト)。行 = dict(kind='ins'|'note', …)。"""
    name, fn, note = g.DEMO_BANKS[idx]
    clear = dict(zip(fn.__code__.co_freevars, (c.cell_contents for c in fn.__closure__)))['clear']
    p = programs.PROGRAMS[name]()[0]
    src = p.src
    q = g.clear_out(p) if clear else p
    code = g.assemble(q)
    with open(os.path.join(HERE, 'demo_rom.bin'), 'rb') as f:
        rom = f.read()[idx * g.BANK_SIZE:idx * g.BANK_SIZE + len(code)]
    if bytes(code) != rom:
        raise SystemExit(f'バンク{idx} {name}: demo_rom.bin と食い違う（--demo で作り直すこと）')

    off = len(CLEAR_PORTS) if clear else 0
    labels = {}
    for k, v in p.labels.items():
        labels.setdefault(v + off * 2, []).append(k)

    rows, used = [], set()
    if clear:
        rows.append(dict(kind='note', text='使わない表示を消す（OUT はリセットで不定）'))
    for i, (op, args) in enumerate(q.prog):
        cm = ''
        if i >= off:
            line = src[i - off]
            if line:
                for k, t in lead_comments(line):
                    if k not in used:
                        used.add(k)
                        rows.append(dict(kind='note', text=t))
                if line not in used:
                    used.add(line)
                    cm = comment_of(line)
                if not comment_of(line):
                    k, t = header_comment(line)
                    if k and k not in used:
                        used.add(k)
                        cm = t
        b1, b2 = code[2 * i], code[2 * i + 1]
        rows.append(dict(kind='ins', addr=2 * i, code=f'{b1:02X} {b2:02X}',
                         label=' '.join(labels.get(2 * i, [])), ins=fmt(op, args), cm=cm))
    title = f'バンク {idx}（{idx:X}）  {name}'
    doc = textwrap.dedent(programs.PROGRAMS[name].__doc__ or '').strip()
    return title, note, doc, rows, len(code)


# ---------------------------------------------------------------------
def print_text():
    for idx in range(len(g.DEMO_BANKS)):
        title, note, doc, rows, n = bank_listing(idx)
        print(f'\n===== {title}  {note}  ({n} バイト)')
        for r in rows:
            if r['kind'] == 'note':
                print(f'        ; {r["text"]}')
            else:
                print(f'  {r["addr"]:02X}  {r["code"]}  {r["label"]:<8} {r["ins"]:<16} {r["cm"]}')


# 1ページ目の一覧の「内容・クロック」（TB-04ver2_デモROMバンク表.docx の1ページ目から）。
# ない名前は DEMO_BANKS の説明とクロック「—」で出す。
BANK_TABLE = {
    'showcase': ('命令表示4桁に単語→10進4桁カウンタ', '4Hzで単語→1kHzでカウンタ'),
    'counter': ('4bitカウンタ（0〜F巡回）', '4〜32Hz'),
    'led_flow': ('流れるLED（8コマ／4コマ）', '4〜32Hz'),
    'fibonacci': ('フィボナッチ数列 mod 16・周期24', '4〜32Hz'),
    'life_ca': ('4セルの1次元セルオートマトン・周期15', '4〜32Hz'),
    'pred_prey': ('捕食者と被食者の個体数振動・周期6', '4〜32Hz'),
    'kakezan': ('4×4の掛け算表（16個の積を出して停止）', '4〜32Hz'),
    'hanoi': ('ハノイの塔4枚（再帰）', '512Hz（1手約1秒）'),
    'ishitori': ('石取り（CPUは必勝法）', '1024Hz'),
    'kaprekar': ('カプレカ数（6174に着くまで）', '1024Hz'),
    'rule_ca': ('16セルのセルオートマトン Rule90/30', '1024Hz（約0.8秒/世代）'),
    'collatz': ('コラッツの3n+1（16bit）', '1024Hz（1手約0.5秒）'),
    'calc_normal': ('ふつうの計算機（四則・結果0〜255）', '1024Hz'),
    'calc_rpn': ('逆ポーランド記法の計算機（＋−×）', '1024Hz'),
    'ecosystem': ('生態系ゲーム（草食と肉食の数）', '2048Hz'),
    'melody': ('音と光（きらきら星・Picoが音源とNeoPixel）', '1024Hz'),
    'ramen_charumera': ('ラーメンタイマー＋チャルメラ（キーで開始・20秒・Picoが音源とNeoPixel）',
                        '1024Hz（1カウント約1秒）'),
}


BANK_DOCX = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'TB-04ver2_デモROMバンク表.docx')


def copy_bank_page(d):
    """TB-04ver2_デモROMバンク表.docx の1ページ目（改ページの手前まで）をそのまま d の先頭に写す。

    表の名前・内容・クロックは DEMO_BANKS と BANK_TABLE で書き直す（バンクの差し替えに追従）。
    バンク表のファイルがなければ False（呼び出し側が自前の1ページ目を出す）。
    """
    import copy
    from docx import Document
    from docx.oxml.ns import qn
    if not os.path.exists(BANK_DOCX):
        return False
    src = Document(BANK_DOCX).element.body
    sect = d.element.body.find(qn('w:sectPr'))
    for el in src:
        if el.tag == qn('w:sectPr') or any(br.get(qn('w:type')) == 'page' for br in el.iter(qn('w:br'))):
            break
        el = copy.deepcopy(el)
        # バンク表の既定は段落間隔0・1行、このリストの既定は後10pt・1.15行＝明示しないと間延びする
        for p in [el] if el.tag == qn('w:p') else el.iter(qn('w:p')):
            ppr = p.get_or_add_pPr()
            sp = ppr.find(qn('w:spacing'))
            if sp is None:
                sp = ppr.makeelement(qn('w:spacing'), {})
                ppr.append(sp)
            for k, v in (('w:after', '0'), ('w:line', '240'), ('w:lineRule', 'auto')):
                if sp.get(qn(k)) is None:
                    sp.set(qn(k), v)
        sect.addprevious(el)

    def put(cell, text):               # 先頭の run の書式を残して文字だけ替える
        ps = cell.paragraphs
        for extra in ps[1:]:
            extra._p.getparent().remove(extra._p)
        runs = ps[0].runs
        for r in runs[1:]:
            r._r.getparent().remove(r._r)
        if runs:
            runs[0].text = text
        else:
            ps[0].add_run(text)

    for row in d.tables[0].rows[1:]:
        idx = int(row.cells[0].text.strip())
        name, _fn, note = g.DEMO_BANKS[idx]
        what, clock = BANK_TABLE.get(name, (note, '—'))
        for cell, text in zip(row.cells[1:], (name, what, clock)):
            put(cell, text)
    for para_ in d.paragraphs:         # リストでは次ページは使い方ではない
        for r in para_.runs:
            if '使い方は次ページ。' in r.text:
                r.text = r.text.replace('使い方は次ページ。', '')
    return True


def make_docx(path):
    """python-docx で A4 縦。日本語は rFonts の eastAsia を明示しないと MS 明朝等に化ける。"""
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_BREAK
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor

    FONT = 'BIZ UDゴシック'           # 英数字が等幅＝リスト向き

    def set_font(run_or_style, size=None, bold=None, color=None):
        f = run_or_style.font
        f.name = FONT
        rpr = run_or_style.element.get_or_add_rPr()
        rf = rpr.find(qn('w:rFonts'))
        if rf is None:
            rf = OxmlElement('w:rFonts')
            rpr.insert(0, rf)
        for k in ('w:ascii', 'w:hAnsi', 'w:eastAsia', 'w:cs'):
            rf.set(qn(k), FONT)
        if size:
            f.size = Pt(size)
        if bold is not None:
            f.bold = bold
        if color:
            f.color.rgb = RGBColor.from_string(color)

    def shade(cell, fill):
        tcpr = cell._tc.get_or_add_tcPr()
        sh = OxmlElement('w:shd')
        sh.set(qn('w:val'), 'clear')
        sh.set(qn('w:color'), 'auto')
        sh.set(qn('w:fill'), fill)
        tcpr.append(sh)

    def no_split_and_header(row, header=False):
        trpr = row._tr.get_or_add_trPr()
        cs = OxmlElement('w:cantSplit')
        trpr.append(cs)
        if header:
            th = OxmlElement('w:tblHeader')     # ページをまたいだら見出し行をくり返す
            trpr.append(th)

    def para(container, text, size=9, bold=False, color=None, space_after=0, keep_next=False):
        pp = container.add_paragraph()
        pf = pp.paragraph_format
        pf.space_before = Pt(0)
        pf.space_after = Pt(space_after)
        pf.line_spacing = 1.0
        pf.keep_with_next = keep_next
        r = pp.add_run(text)
        set_font(r, size, bold, color)
        return pp

    def cell_text(cell, text, size=8.5, bold=False, color=None, italic=False):
        pp = cell.paragraphs[0]
        pf = pp.paragraph_format
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.0
        r = pp.add_run(text)
        set_font(r, size, bold, color)
        r.font.italic = italic

    d = Document()
    st = d.styles['Normal']
    set_font(st, 9)
    sec = d.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin = sec.right_margin = Mm(15)
    sec.top_margin = sec.bottom_margin = Mm(15)

    # ページ番号（フッター中央）
    fp = sec.footer.paragraphs[0]
    fp.alignment = 1
    for kind, txt in (('begin', None), (None, 'PAGE'), ('end', None)):
        r = fp.add_run()
        set_font(r, 8)
        if kind:
            e = OxmlElement('w:fldChar')
            e.set(qn('w:fldCharType'), kind)
        else:
            e = OxmlElement('w:instrText')
            e.set(qn('xml:space'), 'preserve')
            e.text = txt
        r._r.append(e)

    if not copy_bank_page(d):         # バンク表.docx がなければ自前の1ページ目
        para(d, 'TB-04 ver2 展示用デモROM アセンブリリスト', 16, True, space_after=6)
        para(d, 'ROM＝tools/demo_rom.bin（gen_test_rom.py --demo）。SW601 の位置＝バンク。'
                '1命令＝2バイト（4クロック）。番地・コードは16進。', 9, space_after=2)
        para(d, '表記: IN Ri,ポート／OUT ポート,Ri／OUTI ポート,即値／LD Ri,[番地]／ST [番地],Ri／'
                'STI [番地],即値。即値は10進。ADD・SUB は桁上げ付き（CLC＝C を0・SEC＝C を1 にしてから）。'
                '分岐先はラベル名で書いた。; で始まる行は直後の命令の説明。', 9, space_after=6)
        # 目次（バンク一覧）＝内容とクロックは BANK_TABLE（TB-04ver2_デモROMバンク表.docx の1ページ目）
        t = d.add_table(rows=1, cols=4)
        t.style = 'Table Grid'
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        widths = (Mm(16), Mm(32), Mm(82), Mm(50))
        for c, w, h in zip(t.rows[0].cells, widths, ('バンク', '名前', '内容', 'クロック')):
            c.width = w
            cell_text(c, h, 9, True)
            shade(c, 'D9D9D9')
        for idx, (name, _fn, note) in enumerate(g.DEMO_BANKS):
            what, clock = BANK_TABLE.get(name, (note, '—'))
            cs = t.add_row().cells
            for c, w, v in zip(cs, widths, (f'{idx}（{idx:X}）', name, what, clock)):
                c.width = w
                cell_text(c, v, 9)
        para(d, '', 4)
        para(d, '入力は16キーのキーパッドだけ（コード0〜F→IN0・押下DA→IN1 bit0）。DIPは全部OFF。', 9, space_after=2)
        para(d, '1〜6はver1からの移植。1kHzでは速すぎて読めないので4〜32Hzで見る。', 9)

    widths = (Mm(11), Mm(14), Mm(18), Mm(32), Mm(105))
    for idx in range(len(g.DEMO_BANKS)):
        title, note, doc, rows, n = bank_listing(idx)
        pb = d.add_paragraph()
        pb.add_run().add_break(WD_BREAK.PAGE)
        pb.paragraph_format.space_after = Pt(0)
        para(d, title, 13, True, space_after=2, keep_next=True)
        para(d, f'{note}　（{n // 2} 命令・{n} バイト）', 9, color='404040', space_after=4)
        for blk in doc.split('\n\n'):
            text = ' '.join(s.strip() for s in blk.split('\n'))
            para(d, text, 8.5, color='404040', space_after=3)

        t = d.add_table(rows=1, cols=5)
        t.style = 'Table Grid'
        hdr = t.rows[0]
        no_split_and_header(hdr, True)
        for c, w, h in zip(hdr.cells, widths, ('番地', 'コード', 'ラベル', '命令', 'コメント')):
            c.width = w
            cell_text(c, h, 8.5, True)
            shade(c, 'D9D9D9')
        for r in rows:
            row = t.add_row()
            no_split_and_header(row)
            cs = row.cells
            for c, w in zip(cs, widths):
                c.width = w
            if r['kind'] == 'note':
                m = cs[0].merge(cs[4])
                cell_text(m, '; ' + r['text'], 8.5, color='1F4E79')
                shade(m, 'EEF3F8')
            else:
                for c, v in zip(cs, (f'{r["addr"]:02X}', r['code'], r['label'], r['ins'], r['cm'])):
                    cell_text(c, v, 8.5, bold=(c is cs[2]))
    d.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--text', action='store_true', help='docx を作らず標準出力へ')
    ap.add_argument('-o', default=os.path.join(HERE, '..', 'TB-04ver2_デモROMリスト.docx'))
    args = ap.parse_args()
    if args.text:
        print_text()
    else:
        make_docx(args.o)
        print('wrote', os.path.abspath(args.o))


if __name__ == '__main__':
    main()
