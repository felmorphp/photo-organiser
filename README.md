# Photo Organizer 📷

Organizador personal de fotos y videos con galería web visual estilo Google Fotos / Apple Fotos, carruseles rápidos, miniaturas cacheadas en SSD, geolocalización offline y mapa interactivo de viajes.

## Estructura del proyecto

```text
photo-organizer/
├── run.py                  # Arranca el servidor web Flask y la galería visual
├── organize_batch.py       # Importa y organiza nuevas carpetas de fotos y videos
├── index_locations.py      # Indexa GPS EXIF y ciudades offline en SQLite
├── photo_organizer/        # Paquete principal (app, database, geo, scanner, copier, paths)
├── templates/              # Plantillas HTML (index.html, photos.html)
├── static/                 # Estilos y cliente JS de la galería visual y el mapa
├── tools/                  # Extractor nativo macOS AVFoundation (video_thumb.m)
├── legacy/                 # Scripts históricos de migraciones anteriores
└── requirements.txt
```

## Cómo organizar una nueva carpeta del móvil

Copia el backup del móvil al volumen de entrada y ejecuta:

```bash
# Vista previa sin copiar nada
/usr/local/bin/python3 organize_batch.py --source /Volumes/second/<carpeta> --dry-run

# Ejecutar organización (fotos + videos >= 20s + detección de duplicados + GPS)
/usr/local/bin/python3 organize_batch.py --source /Volumes/second/<carpeta>
```

Estructura generada en `/Volumes/first/fotos`:
- **Fotos:** `YYYY/MM/W1..W4/<n>.<ext>` (se omiten capturas de pantalla y duplicados)
- **Videos (≥ 20 s):** `YYYY/MM/videos/video<n>_date_YYYY_MM_DD.<ext>`

## Galería visual, buscador y mapa de viajes

```bash
/usr/local/bin/python3 run.py --port 5050
```

Abre en el navegador:
- **Galería visual:** `http://127.0.0.1:5050/photos`
- **Panel de control:** `http://127.0.0.1:5050/`

### Funcionalidades principales
- **Navegación con efecto zoom:** Años → Meses (portadas aleatorias) → Semanas (`Semana 1 del 1 al 7 de ...`) → Carruseles rápidos de máximo 15 fotos.
- **Visor en pantalla completa (Lightbox):** navegación con teclado/táctil, zoom 2×, tira de miniaturas inferior y presentación automática.
- **Miniaturas cacheadas en SSD:** fotos redimensionadas con orientación EXIF corregida y previews de video en el segundo `1.0` vía `ffmpeg` (compatible con VP9, AVC, HEVC, MOV).
- **Geolocalización y lugares personalizados:** ciudades automáticas desde EXIF offline (`reverse-geocode`) + botón `📍 Lugar` para etiquetar meses y semanas sin GPS.
- **Buscador instantáneo:** busca por ciudad, mes o año directamente desde la barra superior.
- **Mapa interactivo de viajes:** visualiza todos tus lugares con GPS en OpenStreetMap y abre directamente las fotos tomadas en cada ciudad.

## Indexación GPS offline

```bash
/usr/local/bin/python3 index_locations.py --all
```

*(Es reanudable: las fotos ya comprobadas se omiten automáticamente en ejecuciones futuras.)*
