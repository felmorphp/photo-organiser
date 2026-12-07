import os
from pathlib import Path

def create_all_weeks_structure(dest_root, start_year=2000, end_year=2026):
    for year in range(start_year, end_year+1):
        for month in range(1, 13):
            # Calculate the first and last week number for the month
            for week in range(0, 54):  # 0-53, covers all possible weeks
                folder = Path(dest_root) / f"{year:04d}" / f"{month:02d}" / f"W{week}"
                folder.mkdir(parents=True, exist_ok=True)

if __name__ == "__main__":
    create_all_weeks_structure("/Volumes/helper512/fotos", 2000, 2026)
    print("Estructura de carpetas ano/mes/semana creada para 2000-2026.")
