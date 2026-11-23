# TB-04 ver2（アドレス 8bit 版）

TB-04 の2世代目です。データは 4bit のまま、アドレスを 8bit（256語）に広げ、RAM とスタックを加えました。
12bit アドレスの ver3 へ向けた通過点として作り、2026年10月にテストプログラムで全命令の動作を確認しました。
リポジトリ全体の説明は [トップの README](../README.md) を参照してください。

![TB-04 ver2 の実機](tb04_ver2.jpg)

左は演算基板（上）と制御基板（下）を重ねたもの、右は IF 板、右端はクロック供給ユニット [`clock4096`](../peripherals/clock4096/)。

## アーキテクチャ

| 項目 | 仕様 |
|---|---|
| データ幅 | 4bit |
| アドレス幅 | 8bit（256語） |
| 命令形式 | 固定2語（2バイト）。1語目の上位ニブルが opcode、`E`/`F` は 8bit opcode へのプレフィックス |
| 命令数 | 34命令（ロード/ストア・PUSH/POP・CALL/RET・条件分岐4種・シフト/ローテートなど） |
| 汎用レジスタ | R0〜R7 |
| フラグ | C（キャリー）、Z（ゼロ）。書き込む命令だけが更新する（クロックゲート方式） |
| ALU | ROM 実装（28C256・入力 13bit・16演算） |
| デコーダ | ROM 実装（28C256 × 3） |
| プログラム ROM | 28C256（ZIF ソケット） |
| RAM・スタック | 6116 1個を共用。スタックは8段（SP は 3bit） |
| 制御タイミング | 4フェーズ（FCH1 → FCH2 → DCR → EXE）、1命令＝4クロック |
| 表示 | 7セグメント表示ユニット [7segIF](../peripherals/7segIF/) を17台直挿し（命令・MD・PC・OUT・IN など）＋ LED |

### メモリマップ

| アドレス | 用途 |
|---|---|
| `0x00`〜`0xBF` | プログラム ROM（192語＝96命令） |
| `0xC0`〜`0xEF` | RAM（データ 4bit） |
| `0xF0`〜`0xF7` | スタック（戻り番地 8bit） |
| `0xF8`〜`0xFB` | IN ポート 0〜3 |
| `0xFC`〜`0xFF` | OUT ポート 0〜3 |

## ブロック図

[![TB-04 ver2 ブロック図](tb04_ver2_block.svg)](tb04_ver2_block.svg)

（PNG 版: [`tb04_ver2_block.png`](tb04_ver2_block.png)。図は `tools/gen_block_diagram.py` で生成）

### ブロックと主な IC

| 基板 | ブロック | 主な IC |
|---|---|---|
| IF 板 | クロック・リセット（水晶は不使用・外付け clock4096 からクロックを入れる） | 74HC14 ＋ clock4096（74HC04・4040） |
| IF 板 | IN ポート ×4 | 74HC244 ×4 |
| IF 板 | OUT ポート ×4 | 74HC377 ×4 |
| 制御基板 | 位相発生（FCH1 / FCH2 / DCR / EXE） | 74HC161・74HC238 |
| 制御基板 | 命令 ROM（ZIF・16バンク） | 28C256 |
| 制御基板 | 命令レジスタ（byte1・byte2） | 74HC273 ×2 |
| 制御基板 | デコーダ ROM ＋ 制御ラッチ | 28C256 ×2・74HC273 ×2 |
| 制御基板 | PC ＋ 分岐先 MUX | 74HC161 ×2・74HC157 ×2 |
| 制御基板 | SP（3bit） | 74HC193 |
| 制御基板 | アドレス源の選択（mAddr / PC / SP / I-O）と IN・OUT ポートの選択 | 74HC244 ×4・74HC138・74HC157・74HC139 |
| 制御基板 | 領域デコード・ゲート群 | 74HC08 ×2・74HC00 ×2・74HCT10・74HC32・74AHC04 |
| 制御基板 | RAM ＋ スタック | 6116 |
| 制御基板 | Y ラッチ・Y ドライバ（MD への書き出し） | 74HC273・74HC244 ×2 |
| 制御基板 | Ri アドレス選択 | 74HC157 |
| 演算基板 | レジスタ R0〜R7（書込先の選択を含む） | 74HC161 ×8・74HC138 |
| 演算基板 | 読出し MUX（a ポート・b ポート） | 74HC253 ×8 |
| 演算基板 | ALU 入力 MUX（a・b） | 74HC253 ×4 |
| 演算基板 | ALU ROM | 28C256 |
| 演算基板 | フラグ C / Z | 74HC74 |
| 演算基板 | デコーダ ROM（ALU 用）＋ ラッチ | 28C256・74HC273 |

IC 68個の型式ごとの説明と、参照番号ごとの使い方は [`IC_LIST.md`](IC_LIST.md) にまとめています。

## 命令セット

1命令＝2語（byte1・byte2）。byte1 の上位ニブルが opcode で、`1110`（E系）・`1111`（F系）のときは下位ニブルまで含めた 8bit が opcode になります。
ビット配置の記号は `iii`=Ri、`jjj`=Rj、`mmmm`=即値、`aaaa aaaa`=番地、`pp`=ポート番号。

| 群 | 命令 | オペランド | byte1 | byte2 | 動作 | Z | C | ALU |
|---|---|---|---|---|---|:-:|:-:|---|
| 単独ニブル | NOP | - | `0000 0000` | `0000 0000` | 何もしない | - | - | NOP |
| 単独ニブル | MOV | Ri,Rj | `0001 0000` | `0iii 0jjj` | Ri←Rj | - | - | PASS_B |
| 単独ニブル | MOVI | Ri,Im4 | `0010 mmmm` | `0iii 0000` | Ri←Im4 | - | - | PASS_A |
| 単独ニブル | LD | Ri,[Im8] | `0011 0iii` | `aaaa aaaa` | Ri←MEM[Im8] | - | - | PASS_B |
| 単独ニブル | ST | [Im8],Ri | `0100 0iii` | `aaaa aaaa` | MEM[Im8]←Ri | - | - | PASS_A |
| 単独ニブル | STI | [Im8],Im4 | `0101 mmmm` | `aaaa aaaa` | MEM[Im8]←Im4 | - | - | PASS_A |
| 単独ニブル | （予約） | - | `0110/0111/1000` | — | ver3（12bitアドレス化）拡張用に温存（3枠） | - | - | - |
| E系 | JMP | Addr | `1110 0000` | `aaaa aaaa` | PC←Addr | - | - | - |
| E系 | JC | Addr | `1110 0001` | `aaaa aaaa` | C==1でPC←Addr | - | - | - |
| E系 | JNC | Addr | `1110 0010` | `aaaa aaaa` | C==0でPC←Addr | - | - | - |
| E系 | JZ | Addr | `1110 0011` | `aaaa aaaa` | Z==1でPC←Addr | - | - | - |
| E系 | JNZ | Addr | `1110 0100` | `aaaa aaaa` | Z==0でPC←Addr | - | - | - |
| E系 | CALL | Addr | `1110 0101` | `aaaa aaaa` | MEM[SP]←PC; PC←Addr; SP-- | - | - | - |
| E系 | RET | - | `1110 0110` | `0000 0000` | SP++; PC←MEM[SP] | - | - | - |
| 擬似 | HALT | - | — | — | PC←自番地（JMP $ に展開）。opcode 1110 0111 は予約 | - | - | - |
| E系 | PUSH | Ri | `1110 1000` | `0iii 0000` | MEM[SP]←Ri; SP-- | - | - | PASS_A |
| E系 | POP | Ri | `1110 1001` | `0iii 0000` | SP++; Ri←MEM[SP] | - | - | PASS_B |
| E系 | IN | Ri,port | `1110 1010` | `0iii 00pp` | Ri←IN[port] | ○ | - | PASS_B |
| E系 | OUT | port,Ri | `1110 1011` | `0iii 00pp` | OUT[port]←Ri | - | - | PASS_A |
| E系 | OUTI | port,Im4 | `1110 1100` | `00pp mmmm` | OUT[port]←Im4 | - | - | PASS_A |
| F系 | CP | Ri,Rj | `1111 0000` | `0iii 0jjj` | Ri−Rj（フラグのみ） | ○ | ○ | SUB |
| F系 | AND | Ri,Rj | `1111 0001` | `0iii 0jjj` | Ri←Ri&Rj | ○ | - | AND |
| F系 | OR | Ri,Rj | `1111 0010` | `0iii 0jjj` | Ri←Ri\|Rj | ○ | - | OR |
| F系 | XOR | Ri,Rj | `1111 0011` | `0iii 0jjj` | Ri←Ri^Rj | ○ | - | XOR |
| F系 | NOT | Ri | `1111 0100` | `0iii 0000` | Ri←!Ri | ○ | - | NOT |
| F系 | SHL | Ri | `1111 0101` | `0iii 0000` | [C,Ri]←[Ri,0] | ○ | ○ | SHL |
| F系 | SHR | Ri | `1111 0110` | `0iii 0000` | [Ri,C]←[0,Ri] | ○ | ○ | SHR |
| F系 | ROL | Ri | `1111 0111` | `0iii 0000` | Ri←{Ri[2:0],Ri[3]} | - | - | ROL |
| F系 | ROR | Ri | `1111 1000` | `0iii 0000` | Ri←{Ri[0],Ri[3:1]} | - | - | ROR |
| F系 | ADD | Ri,Rj | `1111 1001` | `0iii 0jjj` | [C,Ri]←Ri+Rj+Cin | ○ | ○ | ADD |
| F系 | ADDI | Ri,Im | `1111 1010` | `0iii mmmm` | [C,Ri]←Ri+Im+Cin | ○ | ○ | ADD |
| F系 | SUB | Ri,Rj | `1111 1011` | `0iii 0jjj` | [C,Ri]←Ri−Rj−1+Cin | ○ | ○ | SUB |
| F系 | SUBI | Ri,Im | `1111 1100` | `0iii mmmm` | [C,Ri]←Ri−Im−1+Cin | ○ | ○ | SUB |
| F系 | CLC | - | `1111 1101` | `0000 0000` | C←0 | - | ○ | CLC(14) |
| F系 | SEC | - | `1111 1110` | `0000 0000` | C←1 | - | ○ | SEC(15) |
| F系 | （予約） | - | `1111 1111` | — | 将来用に予約 | - | - | - |

- Z・C の `○` はその命令でフラグを更新、`-` は保持します。`Cin` は現在の C です（`ADD`・`SUB` の前に `CLC`／`SEC` で整えます）
- `LD`・`ST` だけは Ri を byte1 に持ちます
- 先頭ニブルが `6`〜`D` の未定義命令は NOP として動きます

## ALU コード

ALU は ROM（入力 13bit＝a 4bit・b 4bit・コード 4bit・Cin）で、結果 y と Cout・Z（＝y==0）を出します。
フラグに採用するかどうかは、命令ごとにデコーダが決めます（上の表の Z・C 列）。

| コード | 名前 | y | Cout |
|:-:|---|---|---|
| 0 | NOP | 0 | 0 |
| 1 | PASS_A | a | 0 |
| 2 | PASS_B | b | 0 |
| 3 | AND | a & b | 0 |
| 4 | OR | a \| b | 0 |
| 5 | XOR | a ^ b | 0 |
| 6 | NOT | ~a | 0 |
| 7 | SHL | {a[2:0], 0} | a[3] |
| 8 | SHR | {0, a[3:1]} | a[0] |
| 9 | ROL | {a[2:0], a[3]} | 0 |
| 10 | ROR | {a[0], a[3:1]} | 0 |
| 11 | ADD | a + b + Cin | 桁上げ |
| 12 | SUB | a − b − 1 + Cin | 0＝借り |
| 13 | （予約） | 0 | 0 |
| 14 | CLC | 0 | 0 |
| 15 | SEC | 0 | 1 |

## ディレクトリ

```
ver2/
  hardware/
    基板分割_0827/    実際に製作した3枚の基板（回路図・PCB）
      TB04addr8bit_if/     IF 板（クロック・リセット・入出力）
      TB04addr8bit_ctrl/   制御基板
      TB04addr8bit_alu/    演算基板
    footprints/       カスタムフットプリント
  sim/                Python による CPU モデル・アセンブラ・デモプログラム・テスト
  tools/              ROM データ生成ツール（ALU / デコーダ / ブリングアップ用テスト ROM）と生成済み ROM
  ver2_decoder_truthtable.csv   デコーダ ROM の真理値表（gen_decoder_rom.py の入力）
  pico_codes/         Pico PIO 高速ロジックアナライザ（8ns 分解能）・音と光デモの Pico 側
  IC_LIST.md          IC 68個の型式ごとの説明と使い方
  tb04_ver2_block.svg / .png   ブロック図（tools/gen_block_diagram.py で生成）
  tb04_ver2.jpg       実機の写真
```

KiCAD は 10.0 で作成しています（9.0 では開けません）。

KiCAD がなくても見られるように、回路図の PDF を置いています（KiCAD 10.0 から出力）。

- IF 板: [`TB04addr8bit_if.pdf`](hardware/基板分割_0827/TB04addr8bit_if/TB04addr8bit_if.pdf)（4ページ）
- 制御基板: [`TB04addr8bit_ctrl.pdf`](hardware/基板分割_0827/TB04addr8bit_ctrl/TB04addr8bit_ctrl.pdf)（10ページ）
- 演算基板: [`TB04addr8bit_alu.pdf`](hardware/基板分割_0827/TB04addr8bit_alu/TB04addr8bit_alu.pdf)（6ページ）

PDF も回路図ファイルと同じく、下の「回路図と実機の違い」にある変更は反映していません。

`hardware/TB04addr8bit_copy/` は、3枚に分割する前の1枚の回路図です（分割作業の元にした版で、その後の基板側の修正は反映していません）。

3枚の基板はケーブル（40ピン＋40ピン＋20ピン）で IF 板－制御基板－演算基板の順につなぎます。**20ピンのケーブルは 180°ひねって挿します。**

## 回路図と実機の違い

公開している回路図・PCB に対して、実機では次の点を変えています（回路図には反映していません）。

- **クロック**：IF 板の水晶発振（32.768kHz＋74HC4060）は、周波数が安定しなかったため使っていません。代わりに外付けのクロック供給ユニット [`clock4096`](../peripherals/clock4096/) からクロックを入れています。IF 板の手動クロックの信号をユニットへ回し、ユニットのスライドスイッチで切り替えた出力を IF 板の `CLK_CPU` につないでいます。
- **RAM の書込パルス**：CALL でスタックに誤って書き込む不具合の対策として、制御基板の `U1509` の 9 番ピンを浮かせ、パッドとの間に 1kΩ を直列に入れ、9 番ピンと GND の間に 220pF をつないでいます（クロックを約 150ns 遅らせる）。経緯は完成編の記事を参照してください。
- **部品**：`U1509` は 74HC10 の代わりに 74HCT10 を使っています（入手性のため。理由は [`IC_LIST.md`](IC_LIST.md#74hct10)）。IF 板の 4060（`U502`）は、外付けクロックと出力が競合しないよう抜いています。

## シミュレータと ROM 生成ツール

Python 3 の標準ライブラリだけで動きます。

```
cd ver2/sim
python test_cpu.py                     # 全命令のテスト
python sim.py --prog counter --trace   # 1命令ごとに PC・SP・R0〜R3・C/Z・OUT を表示
python cpu_phase.py --prog countdown   # 4フェーズ（FCH1/FCH2/DCR/EXE）単位で実行
```

デモ（`--prog`）は ver1 から移植した `counter`・`led_flow`・`fibonacci`・`ramen_timer`・`kakezan`・`life_ca`・`pred_prey` と、ver2 用の `calc`・`sec_count`・`showcase`（展示デモ）・`hanoi`・`ishitori`・`kaprekar`・`rule_ca`・`collatz`・`calc_normal`・`calc_rpn`・`ecosystem`・`melody` です。プログラムは `programs.py` に Python のコードで書いています（各デモの説明は関数の docstring）。

`cpu.py`（命令単位）は、命令の実行結果（レジスタ・フラグ・RAM・OUT）が実機と一致します（テスト ROM の期待値をこのモデルで求め、実機は全バンク合格）。実機との違いは次のとおりです。

- リセット直後の C/Z・OUT・RAM を 0 にしています（実機では不定）。
- `cpu_phase.py` は POP/RET の SP 更新などを EXE にまとめており、フェーズ単位では実機と異なるところがあります。
- ns 単位のタイミング（ゲート遅延やヒゲ）は扱いません。

```
cd ver2/tools
python gen_alu_rom.py       # alu_rom.bin / .hex（ALU ROM U603）
python gen_decoder_rom.py   # decoder_romA/B/C.bin / .hex（デコーダ ROM U704/U703/U706）
python gen_test_rom.py      # test_rom.bin / .hex（命令 ROM U604 用・16バンク）
python gen_test_rom.py --demo   # demo_rom.bin / .hex（展示用デモ ROM・16バンク）
```

テスト ROM は 1バンク＝256バイトで、制御基板のロータリースイッチ `SW601` の位置がバンク番号になります。バンク 0〜14 は命令を依存順に1グループずつ確かめるテスト、バンク 15 は展示デモ（`showcase`）です。

デモ ROM のバンクは次のとおりです（シミュレータで確認済み・実機は確認中）。

| バンク | デモ | バンク | デモ |
|---|---|---|---|
| 0 | showcase（単語→10進4桁カウンタ） | 8 | ishitori（石取り・CPU は必勝法） |
| 1 | counter | 9 | kaprekar（カプレカ数 6174） |
| 2 | led_flow | 10 | rule_ca（16セルの Rule90/30） |
| 3 | fibonacci | 11 | collatz（3n+1・16bit） |
| 4 | life_ca | 12 | calc_normal（ふつうの計算機） |
| 5 | pred_prey | 13 | calc_rpn（逆ポーランド記法の計算機） |
| 6 | kakezan | 14 | ecosystem（生態系ゲーム） |
| 7 | hanoi（ハノイの塔4枚・再帰） | 15 | melody（音と光・Pico が音源） |

入力は 16キーのキーパッドだけです（MM74C922：キーコード 0〜F→IN0、押下（DA）→IN1 の bit0）。DIP は全部 OFF にしておきます（DIP は直列抵抗なしで VDD につながるため）。おもな操作は、石取り＝1/2/3 で取る・F で新ゲーム、カプレカ＝数字4桁→A〜F で開始、Rule CA＝9 で Rule90・3 で Rule30、コラッツ＝押すたびに右から1桁入れてやり直す、生態系＝1 で草を植える・2 で狩る・0 で最初から、です。counter・led_flow・life_ca は起動時に IN0 を読むので、キーを押してからリセットします（MM74C922 は最後のキーのコードを保持する）。

## 高速ロジックアナライザ

ブリングアップで見つかった CALL のスタック誤書込（RAM の書込パルスと PC の変化の競合、数十 ns）を測るために作りました。使い方は [`pico_codes/README.md`](pico_codes/README.md) を参照してください。

## 関連記事

- 設計編「【TB-04】4bitCPUの設計（addr 8bit ver）」: <https://tanuki-bayashin.hatenablog.com/entry/2026/11/03/164404>
- 回路図とPCB設計編「【TB-04】4bitCPUの回路図とPCB設計(addr 8bit ver)」: <https://tanuki-bayashin.hatenablog.com/entry/2026/11/05/082909>
- 完成編「【TB-04】4bitCPUの完成（addr 8bit ver）」: <https://tanuki-bayashin.hatenablog.com/entry/2026/11/07/110004>
- 番外編「使ったIC」: <https://tanuki-bayashin.hatenablog.com/entry/2026/11/08/191106>
- デモ動画: <https://www.youtube.com/watch?v=xa86bRDYqcg>
