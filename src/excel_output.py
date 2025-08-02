"""
シフトスケジュール結果をExcelファイルに出力するスクリプト

ShiftScheduler V3の結果をExcelファイルに出力します。
新しいシフト形式（日勤、準夜勤、夜勤、休み）に対応。
"""

import pandas as pd
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows
import os
import shutil
from datetime import datetime, date
from typing import Dict, List, Any, Tuple, Union, Optional
import calendar


class ExcelShiftOutput:
    """Excelファイルにシフトスケジュールを出力するクラス"""

    def __init__(self, source_excel_path: str = "サンプル.xlsx") -> None:
        """
        初期化

        Args:
            source_excel_path: 元のExcelファイルのパス
        """
        self.source_excel_path = source_excel_path
        self.output_excel_path: Optional[str] = None

        # シフト種類の定義（新しい覚書に対応）
        self.DAY_SHIFTS = ["D"]
        self.EVENING_SHIFTS = ["E"]
        self.NIGHT_SHIFTS = ["N"]
        self.ALL_WORK_SHIFTS = self.DAY_SHIFTS + self.EVENING_SHIFTS + self.NIGHT_SHIFTS
        self.SHIFTS = self.ALL_WORK_SHIFTS + ["O"]

        # スタイル定義
        self.styles = {
            "header": {
                "font": Font(bold=True, color="FFFFFF"),
                "fill": PatternFill(
                    start_color="366092", end_color="366092", fill_type="solid"
                ),
                "alignment": Alignment(horizontal="center", vertical="center"),
            },
            "border": Border(
                left=Side(style="thin"),
                right=Side(style="thin"),
                top=Side(style="thin"),
                bottom=Side(style="thin"),
            ),
            # シフト表の色分け用スタイル
            "day_shift": {  # 日勤 - 薄い緑
                "fill": PatternFill(
                    start_color="C8E6C9", end_color="C8E6C9", fill_type="solid"
                ),
                "alignment": Alignment(horizontal="center", vertical="center"),
            },
            "evening_shift": {  # 準夜勤 - 薄いオレンジ
                "fill": PatternFill(
                    start_color="FFE0B2", end_color="FFE0B2", fill_type="solid"
                ),
                "alignment": Alignment(horizontal="center", vertical="center"),
            },
            "night_shift": {  # 夜勤 - 薄い紫
                "fill": PatternFill(
                    start_color="E1BEE7", end_color="E1BEE7", fill_type="solid"
                ),
                "alignment": Alignment(horizontal="center", vertical="center"),
            },
            "holiday": {  # 休日 - 薄いグレー
                "fill": PatternFill(
                    start_color="E6E6E6", end_color="E6E6E6", fill_type="solid"
                ),
                "alignment": Alignment(horizontal="center", vertical="center"),
            },
            "weekend": {  # 週末・祝日ヘッダー - 薄いピンク
                "font": Font(bold=True, color="FFFFFF"),
                "fill": PatternFill(
                    start_color="FF9999", end_color="FF9999", fill_type="solid"
                ),
                "alignment": Alignment(horizontal="center", vertical="center"),
            },
            "normal": {
                "alignment": Alignment(horizontal="center", vertical="center"),
            },
            # 統計情報の色分け
            "excess": {  # 過剰 - 薄い赤
                "fill": PatternFill(
                    start_color="FFCCCC", end_color="FFCCCC", fill_type="solid"
                ),
                "alignment": Alignment(horizontal="center", vertical="center"),
            },
            "adequate": {  # 充足 - 薄い緑
                "fill": PatternFill(
                    start_color="CCFFCC", end_color="CCFFCC", fill_type="solid"
                ),
                "alignment": Alignment(horizontal="center", vertical="center"),
            },
            "specified_holiday": {  # 指定休日 - 黄色
                "fill": PatternFill(
                    start_color="FFFF99", end_color="FFFF99", fill_type="solid"
                ),
                "alignment": Alignment(horizontal="center", vertical="center"),
            },
        }

    def create_output_file(self) -> str:
        """
        出力用Excelファイルを作成（元ファイルをコピー）

        Returns:
            str: 作成された出力ファイルのパス
        """
        import sys

        # タイムスタンプ付きのファイル名を生成
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = os.path.splitext(os.path.basename(self.source_excel_path))[0]
        filename = f"{base_name}_シフト表_{timestamp}.xlsx"

        # PyInstallerでパッケージ化されている場合は元ファイルと同じディレクトリに保存
        if hasattr(sys, "_MEIPASS"):
            # 元のExcelファイルのディレクトリを取得
            source_dir = os.path.dirname(os.path.abspath(self.source_excel_path))
            self.output_excel_path = os.path.join(source_dir, filename)
        else:
            # 開発環境では従来通り相対パス
            self.output_excel_path = filename

        # 元のExcelファイルをコピー
        shutil.copy2(self.source_excel_path, self.output_excel_path)

        return self.output_excel_path

    def write_shift_schedule(
        self,
        employees_data: Union[pd.DataFrame, List[Dict[str, Any]]],
        requirements_data: Union[pd.DataFrame, List[Dict[str, Any]]],
        result: Union[Dict[str, Any], 'ShiftScheduleResult'],
        weekend_holidays: List[int],
        year: int,
        month: int,
    ) -> None:
        """
        シフトスケジュールをExcelシートに書き出し

        Args:
            employees_data: 従業員データのDataFrame
            requirements_data: 要件データのDataFrame
            result: シフトスケジュール結果
            weekend_holidays: 週末・祝日リスト
            year: 年
            month: 月
        """
        if not self.output_excel_path:
            raise ValueError(
                "出力ファイルが作成されていません。create_output_file()を先に実行してください。"
            )

        # Excelファイルを開く
        workbook = openpyxl.load_workbook(self.output_excel_path)

        # 既存のシフト表関連シートがあれば削除（元データは保持）
        sheets_to_remove = ["シフト表"]
        for sheet_name in sheets_to_remove:
            if sheet_name in workbook.sheetnames:
                del workbook[sheet_name]

        # シフト表シートを作成
        self._create_shift_table(
            workbook,
            employees_data,
            requirements_data,
            result,
            weekend_holidays,
            year,
            month,
        )

        # ファイルを保存
        workbook.save(self.output_excel_path)

        # 保存後に後処理を自動実行
        self.apply_post_processing()

    def _create_shift_table(
        self,
        workbook: openpyxl.Workbook,
        employees_data,  # List[Dict] or pd.DataFrame
        requirements_data,  # List[Dict] or pd.DataFrame
        result: Dict[str, Any],
        weekend_holidays: List[int],
        year: int,
        month: int,
    ):
        """シフト表シートを作成"""
        # シートを一番目の位置に作成
        sheet = workbook.create_sheet("シフト表", 0)

        # 月の日数を取得
        days_in_month = calendar.monthrange(year, month)[1]

        # ヘッダー行の作成
        sheet["A1"] = "従業員名"
        sheet["A1"].font = self.styles["header"]["font"]
        sheet["A1"].fill = self.styles["header"]["fill"]
        sheet["A1"].alignment = self.styles["header"]["alignment"]

        # 日付ヘッダー
        for day in range(1, days_in_month + 1):
            col = day + 1
            cell = sheet.cell(row=1, column=col)
            cell.value = f"{month}/{day}"

            # 週末・祝日のヘッダーは色を変える
            if day in weekend_holidays:
                cell.font = self.styles["weekend"]["font"]
                cell.fill = self.styles["weekend"]["fill"]
                cell.alignment = self.styles["weekend"]["alignment"]
            else:
                cell.font = self.styles["header"]["font"]
                cell.fill = self.styles["header"]["fill"]
                cell.alignment = self.styles["header"]["alignment"]

        # 統計列のヘッダー（空白列を1つ入れる）
        stats_headers = [
            "",  # 空白列
            "D",
            "E",
            "N",
            "出勤日数",
            "理想出勤数",
            "休日",
            "差",
        ]
        for i, header in enumerate(stats_headers):
            col = days_in_month + 2 + i
            cell = sheet.cell(row=1, column=col)
            cell.value = header
            if header:  # 空白列以外にスタイル適用
                cell.font = self.styles["header"]["font"]
                cell.fill = self.styles["header"]["fill"]
                cell.alignment = self.styles["header"]["alignment"]

        # 従業員別シフトデータの書き込み
        # employees_dataがリストの場合とDataFrameの場合の両方に対応
        if isinstance(employees_data, list):
            for emp_idx, emp_data in enumerate(employees_data):
                row = emp_idx + 2
                employee_name = emp_data["name"]

                # 従業員名
                sheet.cell(row=row, column=1).value = employee_name

                # シフトデータ
                if emp_idx in result.schedule:
                    schedule = result.schedule[emp_idx]
                    for day_idx, shift in enumerate(schedule):
                        if day_idx < days_in_month:
                            col = day_idx + 2
                            cell = sheet.cell(row=row, column=col)
                            cell.value = shift
                            # スタイル適用
                            if shift == "D":
                                cell.fill = self.styles["day_shift"]["fill"]
                            elif shift == "E":
                                cell.fill = self.styles["evening_shift"]["fill"]
                            elif shift == "N":
                                cell.fill = self.styles["night_shift"]["fill"]
                            elif shift == "O":
                                # 休日の場合、指定休日かどうかをチェック
                                day_1based = day_idx + 1
                                employee_required_holidays = emp_data.get("fixed_off_days", [])
                                
                                if day_1based in employee_required_holidays:
                                    cell.fill = self.styles["specified_holiday"]["fill"]
                                else:
                                    cell.fill = self.styles["holiday"]["fill"]
                            
                            cell.alignment = self.styles["normal"]["alignment"]
                            cell.border = self.styles["border"]
                
                # 統計情報を計算（リストの場合）
                if emp_idx in result.worker_stats:
                    stats = result.worker_stats[emp_idx]
                    shifts = stats["shifts"]
                    work_days = stats["total_work_days"]
                    ideal_work_days = emp_data.get("ideal_workdays", 20)
                    actual_holidays = stats["holiday_count"]
                    work_diff = work_days - ideal_work_days
                    
                    # 統計データを配置
                    stats_values = [
                        shifts["D"],  # D
                        shifts["E"],  # E
                        shifts["N"],  # N
                        work_days,  # 出勤日数
                        ideal_work_days,  # 理想出勤数
                        actual_holidays,  # 休日
                        work_diff,  # 差
                    ]
                    
                    for i, value in enumerate(stats_values):
                        col = days_in_month + 3 + i  # 空白列を考慮して+3
                        cell = sheet.cell(row=row, column=col)
                        cell.value = value
                        cell.alignment = self.styles["normal"]["alignment"]
                        cell.border = self.styles["border"]
        else:  # pd.DataFrame の場合
            for emp_idx, (_, emp_row) in enumerate(employees_data.iterrows()):
                row = emp_idx + 2
                employee_name = emp_row["従業員"]

                # 従業員名
                sheet.cell(row=row, column=1).value = employee_name

                # シフトデータ
                if emp_idx in result.schedule:
                    schedule = result.schedule[emp_idx]
                    for day_idx, shift in enumerate(schedule):
                        if day_idx < days_in_month:
                            col = day_idx + 2
                            cell = sheet.cell(row=row, column=col)
                            cell.value = shift

                            # スタイル適用
                            if shift == "D":
                                # D - 薄い緑
                                cell.fill = self.styles["day_shift"]["fill"]
                            elif shift == "E":
                                # E - 薄いオレンジ
                                cell.fill = self.styles["evening_shift"]["fill"]
                            elif shift == "N":
                                # N - 薄い紫
                                cell.fill = self.styles["night_shift"]["fill"]
                            elif shift == "O":
                                # 休日の場合、指定休日かどうかをチェック
                                day_1based = day_idx + 1  # 1ベースの日付
                                employee_required_holidays = []

                                # 従業員の指定休日を取得（1ベース）
                                for i in range(1, 6):
                                    col_name = f"休日指定{i}"
                                    if (
                                        col_name in emp_row
                                        and pd.notna(emp_row[col_name])
                                        and emp_row[col_name] > 0
                                    ):
                                        employee_required_holidays.append(
                                            int(emp_row[col_name])
                                        )

                                if day_1based in employee_required_holidays:
                                    # 指定休日 - 黄色
                                    cell.fill = self.styles["specified_holiday"]["fill"]
                                else:
                                    # 通常の休日 - 薄いグレー
                                    cell.fill = self.styles["holiday"]["fill"]

                            cell.alignment = self.styles["normal"]["alignment"]
                        cell.border = self.styles["border"]

                # 統計情報を計算（DataFrameの場合）
                if emp_idx in result.get("worker_stats", {}):
                    stats = result.worker_stats[emp_idx]

                    # 各シフトタイプの回数を計算
                    schedule = result.schedule[emp_idx]
                    day_count = sum(1 for shift in schedule if shift == "D")
                    evening_count = sum(1 for shift in schedule if shift == "E")
                    night_count = sum(1 for shift in schedule if shift == "N")
                    work_days = stats["total_work_days"]
                    # 理想出勤数を取得
                    ideal_work_days = (
                        int(employees_data.iloc[emp_idx]["理想出勤数"])
                        if "理想出勤数" in employees_data.columns
                        else 20
                    )
                    actual_holidays = stats["holiday_count"]
                    work_diff = work_days - ideal_work_days

                    # 統計データを配置
                    stats_values = [
                        day_count,  # D
                        evening_count,  # E
                        night_count,  # N
                        work_days,  # 出勤日数
                        ideal_work_days,  # 理想出勤数
                        actual_holidays,  # 休日
                        work_diff,  # 差
                    ]

                    for i, value in enumerate(stats_values):
                        cell = sheet.cell(row=row, column=days_in_month + 3 + i)
                        cell.value = value
                        cell.alignment = self.styles["normal"]["alignment"]
                        cell.border = self.styles["border"]

                        # 差の列は色分け
                        if i == 6:  # 差の列
                            if work_diff > 0:
                                # 勤務日数が多い場合 - 薄い赤（過剰）
                                cell.fill = self.styles["excess"]["fill"]
                            elif work_diff < 0:
                                # 勤務日数が少ない場合 - 薄い緑（不足）
                                cell.fill = self.styles["adequate"]["fill"]

        # 列幅の調整
        sheet.column_dimensions["A"].width = 15
        for col in range(2, days_in_month + 2):
            sheet.column_dimensions[openpyxl.utils.get_column_letter(col)].width = 8

        # 統計列の幅調整（7列分）
        for i in range(7):
            col_letter = openpyxl.utils.get_column_letter(days_in_month + 3 + i)
            sheet.column_dimensions[col_letter].width = 10

        # 日次統計を下部に追加
        self._add_daily_statistics(
            sheet, result, days_in_month, requirements_data, employees_data, year, month
        )

    def _add_daily_statistics(
        self,
        sheet,
        result: Dict[str, Any],
        days_in_month: int,
        requirements_data: pd.DataFrame,
        employees_data: pd.DataFrame,
        year: int,
        month: int,
    ):
        """シフト表の下部に日次統計を追加"""
        num_employees = len(result.worker_stats)
        summary_start_row = num_employees + 4

        # 日別集計のヘッダー行（新しいシフト体系に対応）
        headers = [
            "理想D",
            "実績D",
            "D管理職",
            "D要管理職",
            "理想E",
            "実績E",
            "E管理職",
            "E要管理職",
            "理想N",
            "実績N",
            "N管理職",
            "N要管理職",
        ]

        for i, header in enumerate(headers):
            cell = sheet.cell(summary_start_row + i, 1)
            cell.value = header
            cell.font = openpyxl.styles.Font(bold=True, size=10)
            cell.fill = openpyxl.styles.PatternFill(
                start_color="F0F0F0", end_color="F0F0F0", fill_type="solid"
            )
            cell.alignment = self.styles["normal"]["alignment"]
            cell.border = self.styles["border"]

        # 各日の統計を配置
        actual_days = len(result.daily_stats)
        for day in range(min(days_in_month, actual_days)):
            col = day + 2
            daily_stat = result.daily_stats[day]

            # 理想値を取得（requirements_dataから）
            if isinstance(requirements_data, list):
                if day < len(requirements_data):
                    req = requirements_data[day]
                    ideal_day = req.get("day_shift", 0)
                    ideal_evening = req.get("evening_shift", 0)
                    ideal_night = req.get("night_shift", 0)
                else:
                    ideal_day = 0
                    ideal_evening = 0
                    ideal_night = 0
            else:  # pd.DataFrame
                if not requirements_data.empty and day < len(requirements_data):
                    req_row = requirements_data.iloc[day]
                    # 新しい覚書ではD/E/Nだが、テンプレートがまだ古い場合に対応
                    ideal_day = req_row.get("D", req_row.get("日勤", 0))
                    ideal_evening = req_row.get("E", req_row.get("準夜勤", 0))
                    ideal_night = req_row.get("N", req_row.get("夜勤", 0))
                else:
                    ideal_day = 0
                    ideal_evening = 0
                    ideal_night = 0

            # 実績値を計算
            actual_day = daily_stat.get("D", 0)
            actual_evening = daily_stat.get("E", 0)
            actual_night = daily_stat.get("N", 0)

            # 各シフトの詳細集計（管理職、要管理職）
            day_management_count = 0
            day_needs_manager_count = 0
            evening_management_count = 0
            evening_needs_manager_count = 0
            night_management_count = 0
            night_needs_manager_count = 0

            # 従業員別のシフト情報から集計
            for e in range(len(result.worker_stats)):
                employee_shift = result.schedule[e][day]

                # 従業員データを取得（employees_dataから）
                if isinstance(employees_data, list):
                    employee_row = employees_data[e] if e < len(employees_data) else None
                else:
                    employee_row = employees_data.iloc[e] if not employees_data.empty and e < len(employees_data) else None

                if employee_row is not None:
                    is_manager = employee_row.get("管理職", "") == "○"
                    needs_manager = employee_row.get("要管理職", "") == "○"

                    # D シフトの場合
                    if employee_shift == "D":
                        if is_manager:
                            day_management_count += 1
                        if needs_manager:
                            day_needs_manager_count += 1

                    # E シフトの場合
                    elif employee_shift == "E":
                        if is_manager:
                            evening_management_count += 1
                        if needs_manager:
                            evening_needs_manager_count += 1

                    # N シフトの場合
                    elif employee_shift == "N":
                        if is_manager:
                            night_management_count += 1
                        if needs_manager:
                            night_needs_manager_count += 1

            values = [
                ideal_day,  # 理想日勤
                actual_day,  # 実績日勤
                day_management_count,  # 日勤管理職
                day_needs_manager_count,  # 日勤要管理職
                ideal_evening,  # 理想準夜勤
                actual_evening,  # 実績準夜勤
                evening_management_count,  # 準夜勤管理職
                evening_needs_manager_count,  # 準夜勤要管理職
                ideal_night,  # 理想夜勤
                actual_night,  # 実績夜勤
                night_management_count,  # 夜勤管理職
                night_needs_manager_count,  # 夜勤要管理職
            ]

            for i, value in enumerate(values):
                cell = sheet.cell(summary_start_row + i, col)
                cell.value = value
                cell.alignment = self.styles["normal"]["alignment"]
                cell.border = self.styles["border"]
                cell.font = openpyxl.styles.Font(size=9)

                # 色分け
                if i in [0, 4, 8]:  # 理想値の行（理想日勤、理想準夜勤、理想夜勤）
                    cell.fill = openpyxl.styles.PatternFill(
                        start_color="E6F3FF", end_color="E6F3FF", fill_type="solid"
                    )
                elif i in [1, 5, 9]:  # 実績値の行（実績日勤、実績準夜勤、実績夜勤）
                    if i == 1:  # 実績日勤
                        ideal_value = values[0]  # 理想日勤
                    elif i == 5:  # 実績準夜勤
                        ideal_value = values[4]  # 理想準夜勤
                    else:  # 実績夜勤
                        ideal_value = values[8]  # 理想夜勤

                    actual_value = value

                    if actual_value < ideal_value:
                        # 不足の場合 - 薄い赤
                        cell.fill = self.styles["excess"]["fill"]
                    elif actual_value > ideal_value:
                        # 過剰の場合 - 薄い緑
                        cell.fill = self.styles["adequate"]["fill"]
                    else:
                        # 適正の場合 - デフォルト（色なし）
                        pass
                else:  # 詳細集計行（管理職、要管理職）
                    # デフォルトの背景色
                    cell.fill = openpyxl.styles.PatternFill(
                        start_color="F5F5F5", end_color="F5F5F5", fill_type="solid"
                    )

                    # 要管理職が1以上で管理職が0の場合、管理職のセルを薄い赤に
                    if i == 2:  # 日勤管理職
                        day_needs_manager = values[3]  # 日勤要管理職
                        if day_needs_manager >= 1 and value == 0:
                            cell.fill = self.styles["excess"]["fill"]
                    elif i == 6:  # 準夜勤管理職
                        evening_needs_manager = values[7]  # 準夜勤要管理職
                        if evening_needs_manager >= 1 and value == 0:
                            cell.fill = self.styles["excess"]["fill"]
                    elif i == 10:  # 夜勤管理職
                        night_needs_manager = values[11]  # 夜勤要管理職
                        if night_needs_manager >= 1 and value == 0:
                            cell.fill = self.styles["excess"]["fill"]

        # 統計行の行の高さを調整（12行分）
        for row in range(summary_start_row, summary_start_row + 12):
            sheet.row_dimensions[row].height = 18

    def apply_post_processing(self) -> None:
        """出力されたExcelファイルに後処理を適用"""
        if not self.output_excel_path or not os.path.exists(self.output_excel_path):
            return

        try:
            import openpyxl
            from openpyxl.styles import Font, Border, Side

            wb = openpyxl.load_workbook(self.output_excel_path)
            # 後処理のロジックをここに追加
            wb.save(self.output_excel_path)
        except Exception as e:
            print(f"後処理でエラーが発生しました: {e}")


def test_excel_output() -> None:
    """Excel出力のテスト"""
    from .shift_scheduler import ShiftScheduler, load_excel_data

    print("=== Excel出力テスト開始 ===")

    # エクセルデータの読み込み
    excel_path = (
        "/Users/yozef/Library/CloudStorage/Dropbox/ココナラ/p_Mi/サンプル.xlsx"
    )
    employees_data, requirements_data = load_excel_data(excel_path)

    # スケジューラーの実行
    scheduler = ShiftScheduler(
        employees_data=employees_data,
        requirements_data=requirements_data,
        max_time_seconds=10,
    )

    result = scheduler.create_schedule()

    if result.success:
        # Excel出力
        excel_output = ExcelShiftOutput("サンプル.xlsx")
        output_path = excel_output.create_output_file()

        excel_output.write_shift_schedule(
            employees_data=employees_data,
            requirements_data=requirements_data,
            result=result,
            weekend_holidays=[5, 6, 12, 13, 19, 20, 21, 26, 27],  # 7月の土日祝日
            year=2025,
            month=7,
        )

        print(f"Excel出力完了: {output_path}")
    else:
        print("スケジュール作成に失敗しました")


if __name__ == "__main__":
    test_excel_output()


if __name__ == "__main__":
    pass
