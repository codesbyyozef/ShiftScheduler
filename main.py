"""
シフトスケジューラーのメインプログラム V2

従業員データをExcelから読み込み、シフトスケジューリングを実行します。
"""

import sys
from typing import Any, Dict, List

from src.shift_scheduler import ShiftScheduler, load_excel_data
from src.jp_calendar_utils import get_japanese_holidays, get_weekends
from src.excel_output import ExcelShiftOutput


def main(
    year: int = 2025,
    month: int = 8,
    max_time_seconds: int = 60,
    target_score: int = 0,
    excel_file: str = "シフト表作成テンプレート.xlsx"
) -> bool:
    """
    メイン処理
    
    Args:
        year: 西暦年
        month: 月（1-12）
        max_time_seconds: 演算時間上限（秒）
        target_score: 目標スコア（0の場合は時間まで探索継続、負の値で早期終了）
        excel_file: 入力Excelファイルのパス
        
    Returns:
        bool: 処理成功時True、失敗時False
    """
    print("=== シフトスケジューラー開始 ===")

    # 1. エクセルデータの読み込み
    print("従業員データとシフト要件を読み込み中...")
    try:
        employees_data, requirements_data = load_excel_data(excel_file)
        print(
            f"読み込み完了: {len(employees_data)}名の従業員、{len(requirements_data)}日分のシフト要件"
        )
    except Exception as e:
        print(f"データの読み込みに失敗しました: {e}")
        return False

    # カレンダー情報の取得（V2では土日祝日の判定はまだ実装していない）
    holidays: List[int] = get_japanese_holidays(year, month)
    weekends: List[int] = get_weekends(year, month)
    weekend_holidays: List[int] = sorted(set(weekends + holidays))

    print(f"カレンダー情報: {year}年{month}月")
    print(f"祝日: {holidays}")
    print(f"週末・祝日: {weekend_holidays}")
    print(f"演算設定: 最大{max_time_seconds}秒", end="")
    if target_score != 0:
        print(f", 目標スコア: {target_score}")
    else:
        print()

    # 3. シフトスケジューラーの初期化と実行
    scheduler = ShiftScheduler(
        employees_data=employees_data,
        requirements_data=requirements_data,
        max_time_seconds=max_time_seconds,
        target_score=target_score,
        weekend_holidays=weekend_holidays,
    )

    print("\nシフトスケジューリングを実行中...")
    result = scheduler.create_schedule()

    if result.success:
        print("\n=== シフトスケジューリング成功 ===")
        if result.metadata:
            print(f"完了ステージ: {result.metadata.get('stage_completed', 'unknown')}")
        else:
            print("完了ステージ: unknown")

        # 目標スコア達成の情報を表示
        if result.target_reached:
            print(f"目標スコア {target_score} に達成しました！")

        # 結果表示（従来のprint_detailed_resultsメソッドの代わり）
        print(f"最終スコア: {result.total_score}")
        print(f"解決時間: {result.solve_time:.2f}秒")

        # ペナルティ詳細の表示
        print("\n=== 評価基準別ペナルティ詳細 ===")
        penalty_stats: Dict[str, Dict[str, Any]] = result.penalty_stats or {}
        total_penalty_score: int = 0

        for penalty_type in [
            "workload_fairness",
            "ideal_workdays_deviation",
            "understaffing",
            "de_priority_violation",
            "night_shift_imbalance",
            "isolated_holiday",
        ]:
            if penalty_type in penalty_stats:
                stats: Dict[str, Any] = penalty_stats[penalty_type]
                count: int = stats.get("count", 0)
                score: int = stats.get("score", 0)
                weight: int = stats.get("weight", 0)

                total_penalty_score += score

                # 日本語名の変換
                penalty_name_map = {
                    "workload_fairness": "勤務日数の公平性",
                    "ideal_workdays_deviation": "理想出勤日数偏差",
                    "understaffing": "人員不足",
                    "de_priority_violation": "DE優先違反",
                    "night_shift_imbalance": "夜勤偏り",
                    "isolated_holiday": "飛地休暇",
                }

                penalty_name = penalty_name_map.get(penalty_type, penalty_type)
                print(
                    f"{penalty_name:>12}: {count:3d}件 → スコア{score:4d} (重み:{weight:+2d})"
                )

        print(f"{'':>12}  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        print(f"{'合計ペナルティ':>12}: {total_penalty_score:4d}")

        if total_penalty_score != result.total_score:
            print(
                f"{'総スコア':>12}: {int(result.total_score):4d} (ペナルティ + その他調整)"
            )
        else:
            print(f"{'総スコア':>12}: {int(result.total_score):4d}")

        # 従業員別シフト割り当て表示
        print("\n=== 従業員別シフト割り当て ===")
        if result.worker_stats and result.schedule:
            for e, worker_stats in result.worker_stats.items():
                schedule_str: str = " ".join(result.schedule[e])
                # V2では新しいシフト形式を使用
                work_days: int = worker_stats["total_work_days"]
                holiday_count: int = worker_stats["holiday_count"]
                print(
                    f"{worker_stats['name']:>12}: {schedule_str} | "
                    f"勤務:{work_days:2d}日 休日:{holiday_count:2d}日"
                )

        # 日別出勤人数表示（最初の5日のみ）
        print("\n=== 日別出勤人数（最初の5日）===")
        if result.daily_stats:
            for d in range(min(5, len(result.daily_stats))):
                daily_stats: Dict[str, int] = result.daily_stats[d]
                print(f"Day{d+1:2d}: {daily_stats}")

        # Excel出力
        print("\nExcelファイルに結果を出力中...")
        try:
            excel_output = ExcelShiftOutput(excel_file)
            output_path = excel_output.create_output_file()
            excel_output.write_shift_schedule(
                employees_data=employees_data,
                requirements_data=requirements_data,
                result=result,
                weekend_holidays=weekend_holidays,
                year=year,
                month=month,
            )
            print(f"Excel出力完了: {output_path}")
        except Exception as e:
            import traceback

            print(f"Excel出力でエラーが発生しました: {e}")
            print("詳細なエラー情報:")
            traceback.print_exc()
            print("シフトスケジューリングは成功しました。")

        return True
    else:
        print(f"\n=== シフトスケジューリング失敗 ===")
        print(result.message or "制約を満たす解が見つかりませんでした。")
        return False


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="シフトスケジューラー")
    parser.add_argument("--year", type=int, default=2025, help="西暦年 (デフォルト: 2025)")
    parser.add_argument("--month", type=int, default=8, help="月 (1-12, デフォルト: 8)")
    parser.add_argument("--time", type=int, default=60, help="演算時間上限（秒, デフォルト: 60）")
    parser.add_argument("--target", type=int, default=0, help="目標スコア (デフォルト: 0)")
    parser.add_argument("--file", type=str, default="シフト表作成テンプレート.xlsx", help="入力Excelファイル")
    
    args = parser.parse_args()
    
    success = main(
        year=args.year,
        month=args.month,
        max_time_seconds=args.time,
        target_score=args.target,
        excel_file=args.file
    )
    sys.exit(0 if success else 1)
