"""
従業員データとシフト要件をExcelファイルから読み込むモジュール

このモジュールは、shift_schedulerで使用するための従業員データと
理想出勤人数データをExcelファイルから取得する機能を提供します。
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Any, Optional
import os


class EmployeeDataLoader:
    """Excelファイルから従業員データとシフト要件を読み込むクラス"""

    def __init__(self, excel_file_path: str = "シフト表作成テンプレート.xlsx") -> None:
        """
        初期化

        Args:
            excel_file_path (str): Excelファイルのパス
        """
        self.excel_file_path = excel_file_path
        self.employee_data = None
        self.ideal_staffing = None

    def load_all_data(self) -> bool:
        """
        全データを読み込む

        Returns:
            bool: 読み込み成功時True、失敗時False
        """
        try:
            if not os.path.exists(self.excel_file_path):
                print(f"エラー: ファイル '{self.excel_file_path}' が見つかりません。")
                return False

            # 従業員データを読み込み
            self.employee_data = self._load_employee_data()

            # 理想出勤人数データを読み込み
            self.ideal_staffing = self._load_ideal_staffing_data()

            print("データの読み込みが完了しました。")
            return True

        except Exception as e:
            print(f"データ読み込み中にエラーが発生しました: {e}")
            return False

    def _load_employee_data(self) -> pd.DataFrame:
        """
        従業員データを読み込む

        Returns:
            pd.DataFrame: 従業員データ
        """
        df = pd.read_excel(self.excel_file_path, sheet_name="従業員データ")

        # NaNを適切な値に置き換え（休日指定）
        for i in range(1, 4):  # 休日指定1-3
            col_name = f"休日指定{i}"
            if col_name in df.columns:
                df[col_name] = df[col_name].fillna(0).astype(int)

        # 新しいテンプレートでは出勤指定列がないため、この処理をスキップ
        # Day1列も新しいテンプレートにはない

        # 夜勤率のデフォルト値を設定（新しいテンプレートにはないため、デフォルト値を設定）
        if "夜勤率" not in df.columns:
            df["夜勤率"] = 0.3
        else:
            df["夜勤率"] = df["夜勤率"].fillna(0.3)

        print(f"従業員データを読み込みました: {len(df)}名の従業員")
        return df

    def _load_ideal_staffing_data(self) -> pd.DataFrame:
        """
        理想出勤人数データを読み込む

        Returns:
            pd.DataFrame: 理想出勤人数データ
        """
        df = pd.read_excel(self.excel_file_path, sheet_name="理想出勤人数")

        print(f"理想出勤人数データを読み込みました: {len(df)}日分")
        return df

    def get_employee_list(self) -> List[Dict[str, Any]]:
        """
        従業員リストを辞書形式で取得

        Returns:
            List[Dict]: 従業員情報の辞書のリスト
        """
        if self.employee_data is None:
            raise ValueError(
                "従業員データが読み込まれていません。load_all_data()を先に実行してください。"
            )

        employees = []
        for index, row in self.employee_data.iterrows():
            employee = {
                "id": index,
                "name": row["従業員"],
                "is_manager": row["管理職"] == "○",
                "needs_manager": row["要管理職"] == "○",
                "can_weekend": row["土日祝日"] == "○",
                "can_day_shift": row["D"] == "○",
                "can_evening_shift": row["E"] == "○",
                "can_night_shift": row["N"] == "○",
                "prefers_day_shift": row["DE優先"] == "○",
                "ideal_workdays": int(row["理想出勤数"]),
                "fixed_off_days": [
                    day
                    for day in [
                        row.get("休日指定1", 0),
                        row.get("休日指定2", 0),
                        row.get("休日指定3", 0),
                    ]
                    if pd.notna(day) and day > 0
                ],
                "night_shift_rate": row.get("夜勤率", 0.3),
            }
            employees.append(employee)

        return employees

    def get_daily_staffing_requirements(self) -> List[Dict[str, int]]:
        """
        日別の必要人数を取得

        Returns:
            List[Dict]: 日別の必要人数の辞書のリスト
        """
        if self.ideal_staffing is None:
            raise ValueError(
                "理想出勤人数データが読み込まれていません。load_all_data()を先に実行してください。"
            )

        daily_requirements = []
        for index, row in self.ideal_staffing.iterrows():
            requirement = {
                "day": index + 1,  # 1から始まる日番号
                "day_shift": int(row["D"]),  # 日勤
                "evening_shift": int(row["E"]),  # 準夜勤
                "night_shift": int(row["N"]),  # 夜勤
            }
            daily_requirements.append(requirement)

        return daily_requirements

    def get_shift_scheduler_config(self) -> Dict[str, Any]:
        """
        shift_schedulerで使用する設定を生成

        Returns:
            Dict: shift_schedulerで使用する設定辞書
        """
        if self.employee_data is None or self.ideal_staffing is None:
            raise ValueError(
                "データが読み込まれていません。load_all_data()を先に実行してください。"
            )

        employees = self.get_employee_list()
        daily_requirements = self.get_daily_staffing_requirements()

        # 管理職の判定（例：Worker1-6を管理職とする）
        manager_ids = [
            i
            for i, emp in enumerate(employees)
            if emp["name"]
            in ["Worker1", "Worker2", "Worker3", "Worker4", "Worker5", "Worker6"]
        ]

        config = {
            "num_workers": len(employees),
            "num_days": len(daily_requirements),
            "employees": employees,
            "daily_requirements": daily_requirements,
            "manager_workers": manager_ids,
            "shifts": ["D", "E", "N", "O"],  # 日勤, 準夜勤, 夜勤, 休日
        }

        return config

    def get_shift_scheduler_compatible_config(self) -> Dict[str, Any]:
        """
        現在のshift_scheduler.pyと互換性のある設定を生成

        Returns:
            Dict: shift_schedulerで直接使用できる設定辞書
        """
        if self.employee_data is None or self.ideal_staffing is None:
            raise ValueError(
                "データが読み込まれていません。load_all_data()を先に実行してください。"
            )

        employees = self.get_employee_list()
        daily_requirements = self.get_daily_staffing_requirements()

        # 実際の従業員数と理想出勤人数から適切な制約を計算
        num_workers = len(employees)
        num_days = len(daily_requirements)

        # 日別の必要人数の最小・最大値を計算
        d_requirements = [req["day_shift"] for req in daily_requirements]
        e_requirements = [req["evening_shift"] for req in daily_requirements]
        n_requirements = [req["night_shift"] for req in daily_requirements]

        config = {
            "NUM_WORKERS": num_workers,
            "NUM_DAYS": num_days,
            "SHIFTS": ["D", "E", "N", "O"],
            "NUM_SHIFTS": 4,
            # 管理職設定（Worker1-6を管理職とする）
            "MANAGER_WORKERS": [i for i in range(min(6, num_workers))],
            # 1日あたりのシフト人数制約（Excelデータに基づいて設定）
            "MIN_DAILY_D": min(d_requirements),
            "MAX_DAILY_D": max(d_requirements) + 2,  # 少し余裕を持たせる
            "MIN_DAILY_E": min(e_requirements),
            "MAX_DAILY_E": max(e_requirements) + 2,
            "MIN_DAILY_N": min(n_requirements),
            "MAX_DAILY_N": max(n_requirements) + 2,
            "MAX_DAILY_O": num_workers,  # 全員が休日も可能
            # 休日制約定義（Excelデータの平均休暇日数を使用）
            "MIN_OFF_DAYS": int(self.employee_data["休暇日数"].min()),
            "MAX_OFF_DAYS": int(self.employee_data["休暇日数"].max()),
            # ペナルティ定義（既存の値を維持）
            "PENALTY_CONSECUTIVE_OFF": -1,
            "PENALTY_NIGHT_EXCESS": -10,
            "PENALTY_MANAGER_MISSING": -5,
            "PENALTY_FAIRNESS": -2,
            "PENALTY_CONSECUTIVE_WORK": -2,
            # 公平性条件の自動算出
            "FAIR_TOLERANCE": 3,
            # ソルバー設定
            "MAX_SOLVE_TIME_SECONDS": 60,
            "TARGET_SCORE": 0,
            # 従業員の詳細情報
            "employees_detail": employees,
            "daily_requirements_detail": daily_requirements,
        }

        # 公平性条件を計算
        avg_off_days = (config["MIN_OFF_DAYS"] + config["MAX_OFF_DAYS"]) / 2
        avg_shifts = (num_days - avg_off_days) / 3
        config["FAIR_LOWER"] = max(0, round(avg_shifts) - config["FAIR_TOLERANCE"])
        config["FAIR_UPPER"] = round(avg_shifts) + config["FAIR_TOLERANCE"]

        return config

    def generate_shift_scheduler_constants_file(
        self, output_file: str = "shift_config_from_excel.py"
    ):
        """
        Excelデータに基づいてshift_scheduler用の設定ファイルを生成

        Args:
            output_file (str): 出力するファイル名
        """
        config = self.get_shift_scheduler_compatible_config()

        with open(output_file, "w", encoding="utf-8") as f:
            f.write('"""\n')
            f.write("Excelファイルから生成されたshift_scheduler設定\n")
            f.write(
                "このファイルは employee_data_loader.py によって自動生成されました\n"
            )
            f.write('"""\n\n')

            # 基本設定
            f.write(f"NUM_WORKERS = {config['NUM_WORKERS']}\n")
            f.write(f"NUM_DAYS = {config['NUM_DAYS']}\n")
            f.write(f"SHIFTS = {config['SHIFTS']}\n")
            f.write(f"NUM_SHIFTS = {config['NUM_SHIFTS']}\n")
            f.write(f"TARGET_SCORE = {config['TARGET_SCORE']}\n\n")

            # 管理職設定
            f.write("# 管理職設定\n")
            f.write(f"MANAGER_WORKERS = {config['MANAGER_WORKERS']}\n\n")

            # シフト人数制約
            f.write("# 1日あたりのシフト人数制約定義\n")
            f.write(f"MIN_DAILY_D = {config['MIN_DAILY_D']}\n")
            f.write(f"MAX_DAILY_D = {config['MAX_DAILY_D']}\n")
            f.write(f"MIN_DAILY_E = {config['MIN_DAILY_E']}\n")
            f.write(f"MAX_DAILY_E = {config['MAX_DAILY_E']}\n")
            f.write(f"MIN_DAILY_N = {config['MIN_DAILY_N']}\n")
            f.write(f"MAX_DAILY_N = {config['MAX_DAILY_N']}\n")
            f.write(f"MAX_DAILY_O = {config['MAX_DAILY_O']}\n\n")

            # 休日制約
            f.write("# 休日制約定義\n")
            f.write(f"MIN_OFF_DAYS = {config['MIN_OFF_DAYS']}\n")
            f.write(f"MAX_OFF_DAYS = {config['MAX_OFF_DAYS']}\n\n")

            # ペナルティ定義
            f.write("# ペナルティ定義\n")
            f.write(f"PENALTY_CONSECUTIVE_OFF = {config['PENALTY_CONSECUTIVE_OFF']}\n")
            f.write(f"PENALTY_NIGHT_EXCESS = {config['PENALTY_NIGHT_EXCESS']}\n")
            f.write(f"PENALTY_MANAGER_MISSING = {config['PENALTY_MANAGER_MISSING']}\n")
            f.write(f"PENALTY_FAIRNESS = {config['PENALTY_FAIRNESS']}\n")
            f.write(
                f"PENALTY_CONSECUTIVE_WORK = {config['PENALTY_CONSECUTIVE_WORK']}\n\n"
            )

            # 公平性設定
            f.write("# 公平性条件\n")
            f.write(f"FAIR_TOLERANCE = {config['FAIR_TOLERANCE']}\n")
            f.write(f"FAIR_LOWER = {config['FAIR_LOWER']}\n")
            f.write(f"FAIR_UPPER = {config['FAIR_UPPER']}\n\n")

            # ソルバー設定
            f.write("# ソルバー設定\n")
            f.write(f"MAX_SOLVE_TIME_SECONDS = {config['MAX_SOLVE_TIME_SECONDS']}\n\n")

            # 従業員詳細情報をコメントとして追加
            f.write("# 従業員詳細情報（参考）\n")
            f.write(
                "# Format: ID, Name, NightShift, Weekend, VacationDays, PreferredOffDays\n"
            )
            for emp in config["employees_detail"]:
                f.write(
                    f"# {emp['id']:2d}: {emp['name']:8s} 夜勤:{emp['can_night_shift']} 土日:{emp['can_weekend']} 休暇:{emp['vacation_days']}日 希望休日:{emp['preferred_off_days']}\n"
                )

            f.write("\n# 日別必要人数（参考）\n")
            for req in config["daily_requirements_detail"]:
                f.write(
                    f"# Day{req['day']:2d}: D={req['day_shift']:2d} E={req['evening_shift']:2d} N={req['night_shift']:2d}\n"
                )

        print(f"shift_scheduler用設定ファイルを生成しました: {output_file}")

    def print_summary(self) -> None:
        """データの要約を表示"""
        if self.employee_data is None or self.ideal_staffing is None:
            print("データが読み込まれていません。")
            return

        print("\n=== データ要約 ===")
        print(f"従業員数: {len(self.employee_data)}")
        print(f"スケジュール日数: {len(self.ideal_staffing)}")

        # 夜勤可能者の数
        night_shift_capable = len(
            self.employee_data[self.employee_data["夜勤"] == "可"]
        )
        print(f"夜勤可能者: {night_shift_capable}名")

        # 土日祝日勤務可能者の数
        weekend_capable = len(
            self.employee_data[self.employee_data["土日祝日"] == "可"]
        )
        print(f"土日祝日勤務可能者: {weekend_capable}名")

        # 平均休暇日数
        avg_vacation = self.employee_data["休暇日数"].mean()
        print(f"平均休暇日数: {avg_vacation:.1f}日")

        # 理想出勤人数の統計
        print(f"\n理想出勤人数（日勤）: 平均{self.ideal_staffing['D'].mean():.1f}名")
        print(f"理想出勤人数（準夜勤）: 平均{self.ideal_staffing['E'].mean():.1f}名")
        print(f"理想出勤人数（夜勤）: 平均{self.ideal_staffing['N'].mean():.1f}名")


def main() -> None:
    """メイン関数：動作テスト用"""
    loader = EmployeeDataLoader()

    # データを読み込み
    if loader.load_all_data():
        # 要約を表示
        loader.print_summary()

        # 従業員リストを取得
        print("\n=== 従業員リスト ===")
        employees = loader.get_employee_list()
        for emp in employees[:5]:  # 最初の5名のみ表示
            print(
                f"ID:{emp['id']:2d} {emp['name']:8s} 夜勤:{emp['can_night_shift']} 土日:{emp['can_weekend']} 休暇:{emp['vacation_days']}日 希望休日:{emp['preferred_off_days']}"
            )

        if len(employees) > 5:
            print(f"... 他{len(employees) - 5}名")

        # 日別要件を取得
        print("\n=== 日別必要人数（最初の10日） ===")
        daily_reqs = loader.get_daily_staffing_requirements()
        for req in daily_reqs[:10]:
            print(
                f"Day{req['day']:2d}: D={req['day_shift']:2d} E={req['evening_shift']:2d} N={req['night_shift']:2d}"
            )

        if len(daily_reqs) > 10:
            print(f"... 他{len(daily_reqs) - 10}日")

        # shift_scheduler用設定を取得
        print("\n=== shift_scheduler用設定 ===")
        config = loader.get_shift_scheduler_config()
        print(f"従業員数: {config['num_workers']}")
        print(f"日数: {config['num_days']}")
        print(f"管理職: {config['manager_workers']}")
        print(f"シフト種類: {config['shifts']}")

        # shift_schedulerと互換性のある設定を取得
        print("\n=== shift_schedulerと互換性のある設定 ===")
        compatible_config = loader.get_shift_scheduler_compatible_config()
        print(f"NUM_WORKERS: {compatible_config['NUM_WORKERS']}")
        print(f"NUM_DAYS: {compatible_config['NUM_DAYS']}")
        print(f"MANAGER_WORKERS: {compatible_config['MANAGER_WORKERS']}")
        print(f"SHIFTS: {compatible_config['SHIFTS']}")
        print(f"公平性下限: {compatible_config['FAIR_LOWER']}")
        print(f"公平性上限: {compatible_config['FAIR_UPPER']}")
        print(f"最大解決時間（秒）: {compatible_config['MAX_SOLVE_TIME_SECONDS']}")


if __name__ == "__main__":
    main()
