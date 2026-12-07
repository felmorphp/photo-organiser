"""
copy_by_quarters.py
------------------
Copia fotos por trimestres o franjas de 6 meses, con verificación y pausas.
- Cambia el estado de cada foto copiada a 'copied' y marca errores si ocurren.
- Pausa 3 minutos tras cada franja y muestra un muestreo de 10 fotos copiadas.
- Usa copia binaria (shutil.copyfile) para evitar problemas de cp.
"""

import time
import random
import shutil
from pathlib import Path
from datetime import datetime
from photo_organizer.database import _connect, update_photo_copied, update_photo_error

DB_PATH = Path(__file__).parent / "reset_photoorganizer.db"

# Configura aquí los trimestres o franjas a copiar (pares de (año, mes_inicio, mes_fin))
QUARTERS = [
    (2026, 1, 3),   # Enero-Marzo 2026
    (2025, 10, 12), # Octubre-Diciembre 2025
    # Agrega más si lo necesitas
]

PAUSE_SECONDS = 180  # 3 minutos
SAMPLE_SIZE = 10


def get_photos_in_range(year, month_start, month_end):
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM photos
            WHERE status='todo'
              AND strftime('%Y', date_taken)=? 
              AND CAST(strftime('%m', date_taken) AS INTEGER) BETWEEN ? AND ?
            ORDER BY date_taken
            """,
            (str(year), month_start, month_end)
        ).fetchall()
    return rows


def copy_photo_bin(photo):
    src = Path(photo["original_path"])
    dst = Path(photo["dest_path"])
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        # Verifica que el tamaño coincida y no sea todo ceros
        if dst.stat().st_size != src.stat().st_size:
            raise Exception("Tamaño de archivo no coincide tras copia")
        with dst.open("rb") as f:
            chunk = f.read(4096)
            if chunk == b"\x00" * len(chunk):
                raise Exception("Archivo copiado relleno de ceros")
        update_photo_copied(photo["id"], str(dst))
        return True, None
    except Exception as e:
        update_photo_error(photo["id"], str(e))
        return False, str(e)


def sample_and_report(photos):
    sample = random.sample(photos, min(SAMPLE_SIZE, len(photos)))
    print("\nMuestreo de 10 fotos copiadas:")
    for photo in sample:
        dst = Path(photo["dest_path"])
        status = "OK"
        if not dst.exists():
            status = "NO COPIADO"
        else:
            with dst.open("rb") as f:
                chunk = f.read(4096)
                if chunk == b"\x00" * len(chunk):
                    status = "RELLENO DE CEROS"
        print(f"{photo['filename']} -> {dst} [{status}]")


def main():
    for year, m_start, m_end in QUARTERS:
        print(f"\nCopiando fotos de {year}, meses {m_start}-{m_end}...")
        photos = get_photos_in_range(year, m_start, m_end)
        print(f"Total a copiar: {len(photos)}")
        for photo in photos:
            ok, err = copy_photo_bin(photo)
            if not ok:
                print(f"ERROR: {photo['filename']} -> {err}")
        # Muestreo y pausa
        sample_and_report(photos)
        print(f"Pausa de {PAUSE_SECONDS//60} minutos para verificación...")
        time.sleep(PAUSE_SECONDS)
    print("\nCopia por trimestres finalizada.")

if __name__ == "__main__":
    main()
