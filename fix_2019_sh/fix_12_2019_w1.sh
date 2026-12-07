#!/bin/bash

# FUNCIÓN DE COPIA ULTRA-SEGURA (MODO RESCATE)
c() {
    local ori="$1"
    local des="$2"
    
    echo "Copiando: $(basename "$ori")..."
    
    # 1. Limpieza total en destino antes de empezar
    rm -f "$des"
    
    # 2. Copia limpia (sin -p para evitar conflictos de metadatos en el bus)
    cp "$ori" "$des"
    
    # 3. Limpieza de atributos macOS
    xattr -cr "$des" 2>/dev/null
    
    # 4. Forzar al sistema a vaciar el buffer al disco físico
    sync; sync
    
    # 5. Pausa de enfriamiento para el controlador del disco
    sleep 5
    
    # 6. VERIFICACIÓN: Si el archivo mide 0, reintentar una vez
    if [ ! -s "$des" ]; then
        echo "REINTENTANDO (0 KB detectado): $(basename "$des")"
        sleep 10
        cp "$ori" "$des"
        sync
        sleep 5
    fi

    if [ -s "$des" ]; then
        echo "CONFIRMADO [$(du -sh "$des" | cut -f1)]: $des"
    else
        echo "ERROR CRÍTICO: No se pudo escribir $des"
    fi
    echo "-----------------------------------------------"
}

# --- LOTE DE PRUEBA (30 FOTOS ORIGINALES) ---

c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_002356.jpg' '/Volumes/helper512/fotos/2019/12/W1/1.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_014315.jpg' '/Volumes/helper512/fotos/2019/12/W1/2.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_014318.jpg' '/Volumes/helper512/fotos/2019/12/W1/3.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_015825.jpg' '/Volumes/helper512/fotos/2019/12/W1/4.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_015826.jpg' '/Volumes/helper512/fotos/2019/12/W1/5.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_015912.jpg' '/Volumes/helper512/fotos/2019/12/W1/6.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_015912_1.jpg' '/Volumes/helper512/fotos/2019/12/W1/7.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_015939.jpg' '/Volumes/helper512/fotos/2019/12/W1/8.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_020112.jpg' '/Volumes/helper512/fotos/2019/12/W1/9.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_020154.jpg' '/Volumes/helper512/fotos/2019/12/W1/10.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_020155.jpg' '/Volumes/helper512/fotos/2019/12/W1/11.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_020721.jpg' '/Volumes/helper512/fotos/2019/12/W1/12.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_153306.jpg' '/Volumes/helper512/fotos/2019/12/W1/13.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_153307.jpg' '/Volumes/helper512/fotos/2019/12/W1/14.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_153308.jpg' '/Volumes/helper512/fotos/2019/12/W1/15.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_153320.jpg' '/Volumes/helper512/fotos/2019/12/W1/16.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_153500.jpg' '/Volumes/helper512/fotos/2019/12/W1/17.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_153503.jpg' '/Volumes/helper512/fotos/2019/12/W1/18.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_155337.jpg' '/Volumes/helper512/fotos/2019/12/W1/19.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_161925.jpg' '/Volumes/helper512/fotos/2019/12/W1/20.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_162846.jpg' '/Volumes/helper512/fotos/2019/12/W1/21.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_162849.jpg' '/Volumes/helper512/fotos/2019/12/W1/22.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_164310.jpg' '/Volumes/helper512/fotos/2019/12/W1/23.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_164434.jpg' '/Volumes/helper512/fotos/2019/12/W1/24.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_164448.jpg' '/Volumes/helper512/fotos/2019/12/W1/25.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_174946.jpg' '/Volumes/helper512/fotos/2019/12/W1/26.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_175101.jpg' '/Volumes/helper512/fotos/2019/12/W1/27.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_175154.jpg' '/Volumes/helper512/fotos/2019/12/W1/28.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_175938.jpg' '/Volumes/helper512/fotos/2019/12/W1/29.jpg'
c '/Volumes/second/032026/bck/zip/combined_folder/Takeout/Google_Fotos/Photos_from_2019/IMG_20191201_175939.jpg' '/Volumes/helper512/fotos/2019/12/W1/30.jpg'

echo "Lote finalizado. Verifica si estas 30 fotos abren correctamente."