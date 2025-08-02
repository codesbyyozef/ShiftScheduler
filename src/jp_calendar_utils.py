import jpholiday
import datetime
from typing import List


def get_japanese_holidays(year: int, month: int) -> List[int]:
    """
    指定された年月の日本の祝日を取得する（jpholidayライブラリを使用）

    Args:
        year (int): 西暦年
        month (int): 月 (1-12)

    Returns:
        List[int]: その月の祝日の日付のリスト
    """
    holidays = []

    # 指定月の日数を取得
    import calendar

    max_day = calendar.monthrange(year, month)[1]

    # 指定月の各日をチェック
    for day in range(1, max_day + 1):
        date = datetime.date(year, month, day)
        if jpholiday.is_holiday(date):
            holidays.append(day)

    return sorted(holidays)


def get_weekends(year: int, month: int) -> List[int]:
    """
    指定された年月の土曜日と日曜日を取得する

    Args:
        year (int): 西暦年
        month (int): 月 (1-12)

    Returns:
        List[int]: その月の土曜日と日曜日の日付のリスト
    """
    weekends = []

    # 指定月の日数を取得
    import calendar

    max_day = calendar.monthrange(year, month)[1]

    # 指定月の各日をチェック
    for day in range(1, max_day + 1):
        date = datetime.date(year, month, day)
        # 土曜日(5) または 日曜日(6) の場合
        if date.weekday() in [5, 6]:
            weekends.append(day)

    return sorted(weekends)


# テスト用の例
if __name__ == "__main__":
    year = 2025
    month = 7
    # 祝日のテスト
    print(f"{year}年{month}月の祝日: {get_japanese_holidays(year, month)}")
    # 週末のテスト
    print(f"{year}年{month}月の週末: {get_weekends(year, month)}")
