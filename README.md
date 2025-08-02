# ShiftScheduler

OR-Toolsを使用したシフトスケジューリング最適化システム

## 概要

ShiftSchedulerは、医療機関や介護施設などの勤務シフト作成を自動化するPythonアプリケーションです。OR-Tools CP-SAT solverを使用して、複雑な制約条件を満たしながら最適なシフト表を生成します。

## 主な機能

- **制約ベース最適化**: 絶対制約と評価制約を組み合わせた柔軟なシフト作成
- **Excel連携**: Excelテンプレートから従業員データと要件を読み込み、結果もExcelに出力
- **日本の祝日対応**: 土日祝日を考慮したスケジューリング
- **詳細な統計表示**: ペナルティ分析、従業員別統計、日別統計を提供

## シフト種類

- **D**: 日勤
- **E**: 準夜勤  
- **N**: 夜勤
- **O**: 休日

## 制約条件

### 絶対制約（必ず守られる条件）

1. **勤務日数制限**: 最大23日/月
2. **連続勤務制限**: 最大6日連続
3. **シフト間制約**: E→N、N→E の連続勤務禁止
4. **最低人員**: 各シフトに最低1名配置
5. **要管理職制約**: 要管理職者がいる場合、管理職も必ず配置
6. **個人制約**: 従業員ごとのシフト可/不可設定
7. **休日指定**: 指定された日の休日確保

### 評価制約（ペナルティによる最適化）

- 勤務日数の公平性（重み: -2）
- 理想出勤日数からの偏差（重み: -3）
- 人員不足（重み: -10）
- DE優先違反（重み: -5）
- 夜勤偏り（重み: -2）
- 飛地休暇（重み: -1）

## 必要な環境

- Python 3.8+
- OR-Tools
- pandas
- openpyxl
- jpholiday

## インストール

```bash
pip install ortools pandas openpyxl jpholiday
```

## 使用方法

### 基本的な使用方法

```bash
python main.py
```

### コマンドライン引数

```bash
python main.py --year 2025 --month 8 --time 120 --target -100 --file "シフト表作成テンプレート.xlsx"
```

#### 引数の説明

- `--year`: 対象年（デフォルト: 2025）
- `--month`: 対象月（デフォルト: 8）
- `--time`: 演算時間上限（秒、デフォルト: 60）
- `--target`: 目標スコア（デフォルト: 0、0の場合は時間まで探索継続）
- `--file`: 入力Excelファイルパス（デフォルト: "シフト表作成テンプレート.xlsx"）

### プログラムからの使用

```python
from src.shift_scheduler import ShiftScheduler, load_excel_data
from src.jp_calendar_utils import get_japanese_holidays, get_weekends
from src.excel_output import ExcelShiftOutput

# データ読み込み
employees_data, requirements_data = load_excel_data("シフト表作成テンプレート.xlsx")

# カレンダー情報取得
holidays = get_japanese_holidays(2025, 8)
weekends = get_weekends(2025, 8)
weekend_holidays = sorted(set(weekends + holidays))

# スケジューラー実行
scheduler = ShiftScheduler(
    employees_data=employees_data,
    requirements_data=requirements_data,
    max_time_seconds=60,
    target_score=0,
    weekend_holidays=weekend_holidays
)

result = scheduler.create_schedule()

if result.success:
    print(f"スコア: {result.total_score}")
    print(f"解決時間: {result.solve_time:.2f}秒")
    
    # Excel出力
    excel_output = ExcelShiftOutput("シフト表作成テンプレート.xlsx")
    output_path = excel_output.create_output_file()
    excel_output.write_shift_schedule(
        employees_data=employees_data,
        requirements_data=requirements_data,
        result=result,
        weekend_holidays=weekend_holidays,
        year=2025,
        month=8
    )
```

## Excelテンプレート形式

### 従業員データシート

| 従業員 | 管理職 | 要管理職 | 土日祝日 | D | E | N | DE優先 | 理想出勤数 | 休日指定1 | 休日指定2 | 休日指定3 |
|--------|--------|----------|----------|---|---|---|--------|-----------|-----------|-----------|-----------|
| Worker1 | ○ |  | ○ | ○ | ○ | ○ |  | 20 | 5 | 15 | 25 |

### 理想出勤人数シート

| D | E | N |
|---|---|---|
| 4 | 4 | 2 |
| 4 | 4 | 2 |

## 出力結果

### コンソール出力

- シフトスケジューリング結果（成功/失敗）
- 最終スコアと解決時間
- ペナルティ詳細分析
- 従業員別シフト割り当て
- 日別出勤人数統計

### Excel出力

- シフト表（従業員×日付のマトリックス）
- 色分けされたシフト表示（D=緑、E=オレンジ、N=紫、O=グレー）
- 従業員別統計（各シフト回数、出勤日数、理想出勤数との差）
- 日別統計（理想人数 vs 実績人数、管理職・要管理職の配置状況）

## ファイル構成

```
ShiftScheduler/
├── main.py                    # メインプログラム
├── src/
│   ├── shift_scheduler.py     # スケジューリング最適化エンジン
│   ├── excel_output.py        # Excel出力機能
│   ├── employee_data_loader.py # Excelデータ読み込み
│   └── jp_calendar_utils.py   # 日本の祝日・週末判定
├── 覚書.md                    # 制約条件仕様書
└── README.md                  # このファイル
```

## トラブルシューティング

### 解が見つからない場合

1. **制約条件の確認**: 休日指定が多すぎないか、理想出勤人数が実現可能か確認
2. **演算時間の延長**: `--time` パラメータで制限時間を延長
3. **目標スコアの調整**: `--target` パラメータで目標を下げる

### 性能の改善

- 目標スコアを設定して早期終了を促す
- 不要な制約を緩和する
- 従業員数や日数を減らして問題サイズを小さくする

## ライセンス

このプロジェクトはMITライセンスの下で公開されています。

## 更新履歴

- v2.0: OR-Tools CP-SAT solverによる完全な書き直し
- v1.0: 初期版リリース