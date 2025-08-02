"""
ortoolsを使用したシフトスケジューラー

覚書の条件に基づいてシフト表を最適化するモジュール。
- 絶対条件を制約として実装
- 評価条件をペナルティ（目的関数）として実装
"""

import pandas as pd
from ortools.sat.python import cp_model
from typing import Dict, List, Tuple, Any, Optional
import time
from dataclasses import dataclass, field
from .employee_data_loader import EmployeeDataLoader


@dataclass
class ShiftScheduleResult:
    """シフトスケジュール結果を格納するデータクラス"""

    success: bool
    schedule: Optional[Dict[int, List[str]]] = None  # 従業員ID -> シフトリスト
    total_score: int = 0
    solve_time: float = 0.0
    worker_stats: Optional[Dict[int, Dict[str, Any]]] = None
    daily_stats: Optional[List[Dict[str, int]]] = None
    penalty_stats: Optional[Dict[str, Dict[str, Any]]] = None
    metadata: Optional[Dict[str, Any]] = None
    target_reached: bool = False
    message: str = ""


class ShiftScheduler:
    """ortoolsを使用したシフトスケジューラー"""

    def __init__(
        self,
        employees_data: List[Dict[str, Any]],
        requirements_data: List[Dict[str, Any]],
        max_time_seconds: int = 120,
        target_score: int = 0,
        weekend_holidays: Optional[List[int]] = None,
    ) -> None:
        """
        初期化

        Args:
            employees_data: 従業員データのリスト
            requirements_data: 日別必要人数データのリスト
            max_time_seconds: 最大解決時間（秒）
            target_score: 目標スコア
            weekend_holidays: 土日祝日のリスト（1-indexed）
        """
        self.employees_data = employees_data
        self.requirements_data = requirements_data
        self.max_time_seconds = max_time_seconds
        self.target_score = target_score
        self.weekend_holidays = weekend_holidays or []

        self.num_employees = len(employees_data)
        self.num_days = len(requirements_data)
        self.shifts = ["D", "E", "N", "O"]  # 日勤、準夜勤、夜勤、休日
        self.num_shifts = len(self.shifts)

        # ペナルティ重み
        self.penalty_weights = {
            "workload_fairness": -2,  # 勤務日数偏り
            "ideal_workdays_deviation": -3,  # 理想出勤日数偏差
            "understaffing": -10,  # 人員不足
            "de_priority_violation": -5,  # DE優先違反
            "night_shift_imbalance": -2,  # 夜勤偏り
            "isolated_holiday": -1,  # 飛地休暇
        }

        self.model = cp_model.CpModel()
        self.solver = cp_model.CpSolver()
        self.variables = {}
        self.penalty_vars = {}

    def create_schedule(self) -> ShiftScheduleResult:
        """
        シフトスケジュールを作成

        Returns:
            ShiftScheduleResult: スケジュール結果
        """
        start_time = time.time()

        try:
            # 1. 変数の定義
            self._create_variables()

            # 2. 絶対制約の追加
            self._add_absolute_constraints()

            # 3. ペナルティ制約の追加
            self._add_penalty_constraints()

            # 4. 目的関数の設定
            self._set_objective()

            # 5. ソルバー設定
            self.solver.parameters.max_time_in_seconds = self.max_time_seconds
            
            # より良い解を求め続けるための設定
            if self.target_score != 0:
                # 目標スコアが設定されている場合、それ以上で終了
                self.solver.parameters.best_objective_bound = self.target_score
            else:
                # 目標スコアが0の場合、時間まで探索を継続するための設定
                # プリソルブを無効化して時間をかけて探索
                self.solver.parameters.cp_model_presolve = False
                # ランダム性を加えて多様な解を探索
                self.solver.parameters.random_seed = int(time.time() % 1000000)

            # 6. 解の探索
            status = self.solver.Solve(self.model)
            solve_time = time.time() - start_time

            if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
                return self._extract_solution(solve_time, status)
            else:
                return ShiftScheduleResult(
                    success=False,
                    solve_time=solve_time,
                    message=f"解が見つかりませんでした。ステータス: {status}",
                )

        except Exception as e:
            return ShiftScheduleResult(
                success=False,
                solve_time=time.time() - start_time,
                message=f"エラーが発生しました: {str(e)}",
            )

    def _create_variables(self):
        """変数を作成"""
        # メイン変数: shifts[e][d][s] = 従業員eが日dにシフトsにいるかどうか
        self.variables["shifts"] = {}
        for e in range(self.num_employees):
            self.variables["shifts"][e] = {}
            for d in range(self.num_days):
                self.variables["shifts"][e][d] = {}
                for s in range(self.num_shifts):
                    var_name = f"shift_e{e}_d{d}_s{s}"
                    self.variables["shifts"][e][d][s] = self.model.NewBoolVar(var_name)

        # ペナルティ用の補助変数
        self._create_penalty_variables()

    def _create_penalty_variables(self):
        """ペナルティ計算用の補助変数を作成"""
        # 勤務日数偏差用
        max_workdays = min(23, self.num_days)  # 最大23日
        self.penalty_vars["workday_diff"] = {}
        for e in range(self.num_employees):
            self.penalty_vars["workday_diff"][e] = self.model.NewIntVar(
                0, max_workdays, f"workday_diff_e{e}"
            )

        # 理想出勤日数偏差用
        self.penalty_vars["ideal_diff"] = {}
        for e in range(self.num_employees):
            ideal_days = self.employees_data[e].get("ideal_workdays", 20)
            max_diff = max(ideal_days, self.num_days - ideal_days)
            self.penalty_vars["ideal_diff"][e] = self.model.NewIntVar(
                0, max_diff, f"ideal_diff_e{e}"
            )

        # 人員不足ペナルティ用
        self.penalty_vars["understaffing"] = {}
        for d in range(self.num_days):
            for s in range(3):  # D, E, N のみ（Oは除く）
                self.penalty_vars["understaffing"][d, s] = self.model.NewIntVar(
                    0, 10, f"understaffing_d{d}_s{s}"
                )

        # 飛地休暇ペナルティ用
        self.penalty_vars["isolated_holiday"] = {}
        for e in range(self.num_employees):
            for d in range(1, self.num_days - 1):  # 中間の日のみ
                self.penalty_vars["isolated_holiday"][e, d] = self.model.NewBoolVar(
                    f"isolated_holiday_e{e}_d{d}"
                )

        # DE優先違反ペナルティ用
        self.penalty_vars["de_violation"] = {}
        for e in range(self.num_employees):
            if self.employees_data[e].get("prefers_day_shift", False):
                self.penalty_vars["de_violation"][e] = self.model.NewIntVar(
                    0, self.num_days, f"de_violation_e{e}"
                )

        # 夜勤偏りペナルティ用（DE優先でない従業員間）
        non_de_employees = [
            e
            for e in range(self.num_employees)
            if not self.employees_data[e].get("prefers_day_shift", False)
        ]
        if len(non_de_employees) > 1:
            self.penalty_vars["night_imbalance"] = {}
            for e in non_de_employees:
                self.penalty_vars["night_imbalance"][e] = self.model.NewIntVar(
                    0, self.num_days, f"night_imbalance_e{e}"
                )

    def _add_absolute_constraints(self):
        """絶対制約を追加"""
        # 1. 各従業員は各日に1つのシフトのみ
        for e in range(self.num_employees):
            for d in range(self.num_days):
                self.model.Add(
                    sum(
                        self.variables["shifts"][e][d][s]
                        for s in range(self.num_shifts)
                    )
                    == 1
                )

        # 2. 勤務日数は最大23日
        for e in range(self.num_employees):
            work_shifts = sum(
                self.variables["shifts"][e][d][s]
                for d in range(self.num_days)
                for s in range(3)  # D, E, N のみ
            )
            self.model.Add(work_shifts <= 23)

        # 3. 連続勤務は最大6日
        for e in range(self.num_employees):
            for start_day in range(self.num_days - 6):
                consecutive_work = sum(
                    self.variables["shifts"][e][d][s]
                    for d in range(start_day, start_day + 7)
                    for s in range(3)  # D, E, N のみ
                )
                self.model.Add(consecutive_work <= 6)

        # 4. E→N、N→E の禁止
        for e in range(self.num_employees):
            for d in range(self.num_days - 1):
                # E→N禁止
                self.model.Add(
                    self.variables["shifts"][e][d][1]
                    + self.variables["shifts"][e][d + 1][2]
                    <= 1
                )
                # N→E禁止
                self.model.Add(
                    self.variables["shifts"][e][d][2]
                    + self.variables["shifts"][e][d + 1][1]
                    <= 1
                )

        # 5. 各シフトに必ず1人以上
        for d in range(self.num_days):
            for s in range(3):  # D, E, N のみ
                self.model.Add(
                    sum(
                        self.variables["shifts"][e][d][s]
                        for e in range(self.num_employees)
                    )
                    >= 1
                )

        # 6. 要管理職の制約
        for d in range(self.num_days):
            for s in range(3):  # D, E, N のみ
                # 要管理職の合計
                needs_manager_count = sum(
                    self.variables["shifts"][e][d][s]
                    for e in range(self.num_employees)
                    if self.employees_data[e].get("needs_manager", False)
                )

                # 管理職の合計
                managers_count = sum(
                    self.variables["shifts"][e][d][s]
                    for e in range(self.num_employees)
                    if self.employees_data[e].get("is_manager", False)
                )

                # 要管理職がいる場合、管理職も必ず1人以上必要
                # needs_manager_count > 0 ⇒ managers_count >= 1
                # BoolVarを使って制約を作成
                has_needs_manager = self.model.NewBoolVar(f"has_needs_manager_d{d}_s{s}")
                self.model.Add(needs_manager_count >= 1).OnlyEnforceIf(has_needs_manager)
                self.model.Add(needs_manager_count == 0).OnlyEnforceIf(has_needs_manager.Not())
                
                # 要管理職がいる場合（has_needs_manager == True）、管理職も必ず1人以上必要
                self.model.Add(managers_count >= 1).OnlyEnforceIf(has_needs_manager)

        # 7. 従業員のシフト可能性制約
        for e in range(self.num_employees):
            employee = self.employees_data[e]
            for d in range(self.num_days):
                # 日勤不可の場合
                if not employee.get("can_day_shift", True):
                    self.model.Add(self.variables["shifts"][e][d][0] == 0)

                # 準夜勤不可の場合
                if not employee.get("can_evening_shift", True):
                    self.model.Add(self.variables["shifts"][e][d][1] == 0)

                # 夜勤不可の場合
                if not employee.get("can_night_shift", True):
                    self.model.Add(self.variables["shifts"][e][d][2] == 0)

                # 土日祝日勤務不可の場合
                if (
                    not employee.get("can_weekend", True)
                    and (d + 1) in self.weekend_holidays
                ):
                    # 土日祝日は休日のみ
                    self.model.Add(self.variables["shifts"][e][d][3] == 1)

        # 8. 休日指定制約
        for e in range(self.num_employees):
            employee = self.employees_data[e]
            fixed_off_days = employee.get("fixed_off_days", [])
            if isinstance(fixed_off_days, (list, tuple)):
                for day in fixed_off_days:
                    try:
                        day_int = int(day)
                        if 1 <= day_int <= self.num_days:
                            # 指定日は必ず休日
                            self.model.Add(self.variables["shifts"][e][day_int - 1][3] == 1)
                    except (ValueError, TypeError):
                        # 無効な日付指定は無視
                        continue

    def _add_penalty_constraints(self):
        """ペナルティ制約を追加"""
        # 1. 勤務日数偏差の計算
        self._add_workload_fairness_constraints()

        # 2. 理想出勤日数偏差の計算
        self._add_ideal_workdays_constraints()

        # 3. 人員不足ペナルティの計算
        self._add_understaffing_constraints()

        # 4. DE優先違反ペナルティの計算
        self._add_de_priority_constraints()

        # 5. 夜勤偏りペナルティの計算
        self._add_night_shift_imbalance_constraints()

        # 6. 飛地休暇ペナルティの計算
        self._add_isolated_holiday_constraints()

    def _add_workload_fairness_constraints(self):
        """勤務日数の公平性制約"""
        # 平均勤務日数を計算
        total_required_work = sum(
            req["day_shift"] + req["evening_shift"] + req["night_shift"]
            for req in self.requirements_data
        )
        # 四捨五入で平均を計算
        avg_workdays = round(total_required_work / self.num_employees)

        for e in range(self.num_employees):
            workdays = sum(
                self.variables["shifts"][e][d][s]
                for d in range(self.num_days)
                for s in range(3)  # D, E, N のみ
            )

            # 平均からの偏差を計算
            self.model.Add(
                self.penalty_vars["workday_diff"][e] >= workdays - avg_workdays
            )
            self.model.Add(
                self.penalty_vars["workday_diff"][e] >= avg_workdays - workdays
            )

    def _add_ideal_workdays_constraints(self):
        """理想出勤日数偏差制約"""
        for e in range(self.num_employees):
            ideal_days = self.employees_data[e].get("ideal_workdays", 20)
            workdays = sum(
                self.variables["shifts"][e][d][s]
                for d in range(self.num_days)
                for s in range(3)  # D, E, N のみ
            )

            # 理想からの偏差を計算
            self.model.Add(self.penalty_vars["ideal_diff"][e] >= workdays - ideal_days)
            self.model.Add(self.penalty_vars["ideal_diff"][e] >= ideal_days - workdays)

    def _add_understaffing_constraints(self):
        """人員不足ペナルティ制約"""
        for d in range(self.num_days):
            req = self.requirements_data[d]
            required = [req["day_shift"], req["evening_shift"], req["night_shift"]]

            for s in range(3):  # D, E, N のみ
                actual = sum(
                    self.variables["shifts"][e][d][s] for e in range(self.num_employees)
                )
                shortage = required[s] - actual
                self.model.Add(self.penalty_vars["understaffing"][d, s] >= shortage)
                self.model.Add(self.penalty_vars["understaffing"][d, s] >= 0)

    def _add_de_priority_constraints(self):
        """DE優先違反ペナルティ制約"""
        for e in range(self.num_employees):
            if self.employees_data[e].get("prefers_day_shift", False):
                night_shifts = sum(
                    self.variables["shifts"][e][d][2]  # 夜勤
                    for d in range(self.num_days)
                )
                self.model.Add(self.penalty_vars["de_violation"][e] == night_shifts)

    def _add_night_shift_imbalance_constraints(self):
        """夜勤偏りペナルティ制約"""
        non_de_employees = [
            e
            for e in range(self.num_employees)
            if not self.employees_data[e].get("prefers_day_shift", False)
        ]

        if len(non_de_employees) > 1:
            # 平均夜勤日数を計算
            total_night_required = sum(
                req["night_shift"] for req in self.requirements_data
            )
            # 四捨五入で平均を計算
            avg_night = round(total_night_required / len(non_de_employees))

            for e in non_de_employees:
                night_shifts = sum(
                    self.variables["shifts"][e][d][2]  # 夜勤
                    for d in range(self.num_days)
                )
                # 平均からの偏差
                self.model.Add(
                    self.penalty_vars["night_imbalance"][e] >= night_shifts - avg_night
                )
                self.model.Add(
                    self.penalty_vars["night_imbalance"][e] >= avg_night - night_shifts
                )

    def _add_isolated_holiday_constraints(self):
        """飛地休暇ペナルティ制約"""
        for e in range(self.num_employees):
            for d in range(1, self.num_days - 1):  # 中間の日のみ
                # 前日と翌日が勤務、当日が休日の場合
                prev_work = sum(self.variables["shifts"][e][d - 1][s] for s in range(3))
                curr_off = self.variables["shifts"][e][d][3]  # 休日
                next_work = sum(self.variables["shifts"][e][d + 1][s] for s in range(3))

                # prev_work == 1 and curr_off == 1 and next_work == 1 → isolated_holiday == 1
                self.model.Add(
                    self.penalty_vars["isolated_holiday"][e, d]
                    >= prev_work + curr_off + next_work - 2
                )

    def _set_objective(self):
        """目的関数を設定"""
        objective_terms = []

        # 1. 勤務日数公平性ペナルティ
        for e in range(self.num_employees):
            objective_terms.append(
                self.penalty_weights["workload_fairness"]
                * self.penalty_vars["workday_diff"][e]
            )

        # 2. 理想出勤日数偏差ペナルティ
        for e in range(self.num_employees):
            objective_terms.append(
                self.penalty_weights["ideal_workdays_deviation"]
                * self.penalty_vars["ideal_diff"][e]
            )

        # 3. 人員不足ペナルティ
        for d in range(self.num_days):
            for s in range(3):
                objective_terms.append(
                    self.penalty_weights["understaffing"]
                    * self.penalty_vars["understaffing"][d, s]
                )

        # 4. DE優先違反ペナルティ
        for e in range(self.num_employees):
            if e in self.penalty_vars["de_violation"]:
                objective_terms.append(
                    self.penalty_weights["de_priority_violation"]
                    * self.penalty_vars["de_violation"][e]
                )

        # 5. 夜勤偏りペナルティ
        if "night_imbalance" in self.penalty_vars:
            for e in self.penalty_vars["night_imbalance"]:
                objective_terms.append(
                    self.penalty_weights["night_shift_imbalance"]
                    * self.penalty_vars["night_imbalance"][e]
                )

        # 6. 飛地休暇ペナルティ
        for e in range(self.num_employees):
            for d in range(1, self.num_days - 1):
                objective_terms.append(
                    self.penalty_weights["isolated_holiday"]
                    * self.penalty_vars["isolated_holiday"][e, d]
                )

        # 目的関数を最大化（ペナルティが負なので、最大化することで最小化になる）
        self.model.Maximize(sum(objective_terms))

    def _extract_solution(self, solve_time: float, status) -> ShiftScheduleResult:
        """解を抽出"""
        # スケジュール抽出
        schedule = {}
        for e in range(self.num_employees):
            schedule[e] = []
            for d in range(self.num_days):
                for s in range(self.num_shifts):
                    if self.solver.Value(self.variables["shifts"][e][d][s]):
                        schedule[e].append(self.shifts[s])
                        break

        # 統計計算
        worker_stats = self._calculate_worker_stats(schedule)
        daily_stats = self._calculate_daily_stats(schedule)
        penalty_stats = self._calculate_penalty_stats()

        return ShiftScheduleResult(
            success=True,
            schedule=schedule,
            total_score=int(self.solver.ObjectiveValue()),
            solve_time=solve_time,
            worker_stats=worker_stats,
            daily_stats=daily_stats,
            penalty_stats=penalty_stats,
            metadata={
                "stage_completed": (
                    "optimal" if status == cp_model.OPTIMAL else "feasible"
                )
            },
            target_reached=(
                self.target_score != 0
                and self.solver.ObjectiveValue() >= self.target_score
            ),
            message="スケジュール作成成功",
        )

    def _calculate_worker_stats(
        self, schedule: Dict[int, List[str]]
    ) -> Dict[int, Dict]:
        """従業員別統計を計算"""
        stats = {}
        for e in range(self.num_employees):
            shifts = schedule[e]
            work_days = sum(1 for s in shifts if s != "O")
            holiday_count = sum(1 for s in shifts if s == "O")

            stats[e] = {
                "name": self.employees_data[e]["name"],
                "shifts": {
                    "D": shifts.count("D"),
                    "E": shifts.count("E"),
                    "N": shifts.count("N"),
                    "O": shifts.count("O"),
                },
                "total_work_days": work_days,
                "holiday_count": holiday_count,
            }
        return stats

    def _calculate_daily_stats(self, schedule: Dict[int, List[str]]) -> List[Dict]:
        """日別統計を計算"""
        stats = []
        for d in range(self.num_days):
            day_stats = {"D": 0, "E": 0, "N": 0, "O": 0}
            for e in range(self.num_employees):
                shift = schedule[e][d]
                day_stats[shift] += 1
            stats.append(day_stats)
        return stats

    def _calculate_penalty_stats(self) -> Dict[str, Dict]:
        """ペナルティ統計を計算"""
        stats = {}

        # 勤務日数公平性
        count = sum(
            1
            for e in range(self.num_employees)
            if self.solver.Value(self.penalty_vars["workday_diff"][e]) > 0
        )
        score = sum(
            self.penalty_weights["workload_fairness"]
            * self.solver.Value(self.penalty_vars["workday_diff"][e])
            for e in range(self.num_employees)
        )
        stats["workload_fairness"] = {
            "count": count,
            "score": int(score),
            "weight": self.penalty_weights["workload_fairness"],
        }

        # 理想出勤日数偏差
        count = sum(
            1
            for e in range(self.num_employees)
            if self.solver.Value(self.penalty_vars["ideal_diff"][e]) > 0
        )
        score = sum(
            self.penalty_weights["ideal_workdays_deviation"]
            * self.solver.Value(self.penalty_vars["ideal_diff"][e])
            for e in range(self.num_employees)
        )
        stats["ideal_workdays_deviation"] = {
            "count": count,
            "score": int(score),
            "weight": self.penalty_weights["ideal_workdays_deviation"],
        }

        # 人員不足
        count = sum(
            1
            for d in range(self.num_days)
            for s in range(3)
            if self.solver.Value(self.penalty_vars["understaffing"][d, s]) > 0
        )
        score = sum(
            self.penalty_weights["understaffing"]
            * self.solver.Value(self.penalty_vars["understaffing"][d, s])
            for d in range(self.num_days)
            for s in range(3)
        )
        stats["understaffing"] = {
            "count": count,
            "score": int(score),
            "weight": self.penalty_weights["understaffing"],
        }

        # DE優先違反
        count = sum(
            1
            for e in self.penalty_vars.get("de_violation", {})
            if self.solver.Value(self.penalty_vars["de_violation"][e]) > 0
        )
        score = sum(
            self.penalty_weights["de_priority_violation"]
            * self.solver.Value(self.penalty_vars["de_violation"][e])
            for e in self.penalty_vars.get("de_violation", {})
        )
        stats["de_priority_violation"] = {
            "count": count,
            "score": int(score),
            "weight": self.penalty_weights["de_priority_violation"],
        }

        # 夜勤偏り
        count = sum(
            1
            for e in self.penalty_vars.get("night_imbalance", {})
            if self.solver.Value(self.penalty_vars["night_imbalance"][e]) > 0
        )
        score = sum(
            self.penalty_weights["night_shift_imbalance"]
            * self.solver.Value(self.penalty_vars["night_imbalance"][e])
            for e in self.penalty_vars.get("night_imbalance", {})
        )
        stats["night_shift_imbalance"] = {
            "count": count,
            "score": int(score),
            "weight": self.penalty_weights["night_shift_imbalance"],
        }

        # 飛地休暇
        count = sum(
            1
            for e in range(self.num_employees)
            for d in range(1, self.num_days - 1)
            if self.solver.Value(self.penalty_vars["isolated_holiday"][e, d]) > 0
        )
        score = sum(
            self.penalty_weights["isolated_holiday"]
            * self.solver.Value(self.penalty_vars["isolated_holiday"][e, d])
            for e in range(self.num_employees)
            for d in range(1, self.num_days - 1)
        )
        stats["isolated_holiday"] = {
            "count": count,
            "score": int(score),
            "weight": self.penalty_weights["isolated_holiday"],
        }

        return stats


def load_excel_data(excel_file_path: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Excelファイルからデータを読み込み、ShiftScheduler用に変換

    Args:
        excel_file_path: Excelファイルのパス

    Returns:
        Tuple[List[Dict], List[Dict]]: (従業員データ, 必要人数データ)
    """
    loader = EmployeeDataLoader(excel_file_path)
    if not loader.load_all_data():
        raise ValueError("Excelデータの読み込みに失敗しました")

    employees = loader.get_employee_list()
    requirements = loader.get_daily_staffing_requirements()

    return employees, requirements


if __name__ == "__main__":
    # テスト実行
    print("=== シフトスケジューラーテスト ===")

    try:
        employees_data, requirements_data = load_excel_data(
            "../シフト表作成テンプレート.xlsx"
        )
        print(
            f"データ読み込み完了: 従業員{len(employees_data)}名, {len(requirements_data)}日間"
        )

        scheduler = ShiftScheduler(
            employees_data=employees_data,
            requirements_data=requirements_data,
            max_time_seconds=60,
            target_score=0,
            weekend_holidays=[6, 7, 13, 14, 20, 21, 27, 28],  # 仮の土日
        )

        result = scheduler.create_schedule()

        if result.success:
            print(f"スケジュール作成成功！")
            print(f"スコア: {result.total_score}")
            print(f"解決時間: {result.solve_time:.2f}秒")

            print("\n従業員別スケジュール:")
            for e, schedule in result.schedule.items():
                name = employees_data[e]["name"]
                schedule_str = " ".join(schedule)
                print(f"{name}: {schedule_str}")
        else:
            print(f"スケジュール作成失敗: {result.message}")

    except Exception as e:
        print(f"エラー: {e}")
        import traceback

        traceback.print_exc()
