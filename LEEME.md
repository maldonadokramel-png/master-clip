# Master Clip 2.0

Convierte un video largo en clips virales listos para Reels, TikTok, Shorts y YouTube. Es gratis y funciona en tu ordenador (Windows y Mac).

## Cómo usarlo
1. Abre **Master Clip**:
   - En Windows aparece un ícono "M" verde junto al reloj.
   - En Mac aparece en la barra de menús, arriba.
2. Pon el video de una de estas formas:
   - Pega un enlace.
   - Pega la ruta de un archivo.
   - Arrástralo a la página.
3. Si quieres, escribe un tema en **Buscar momentos sobre** (por ejemplo: "presupuesto", "el alcalde").
4. Pulsa **Crear clips**.
5. Cada clip tiene cuatro botones:
   - **✏️ Editar**
   - **⬇ Descargar**
   - **🎬 Premiere**
   - **📋 Copiar** (título, descripción y hashtags)

## Funciones
- **Elige los mejores momentos** y les da una puntuación de 0 a 99 con el motivo. También puede buscar por tema.
- **Reencuadre inteligente**:
  - sigue a la persona que está hablando;
  - si cambia de persona, hace un corte seco;
  - si el video tiene franjas negras, las quita.
- **Formatos**: 9:16, 1:1, 4:5 y 16:9.
- **5 estilos de subtítulos**: Clásico, Caja, Pop (palabra a palabra), Minimal y Neón. Resaltan la palabra activa y las palabras clave.
- **Emojis automáticos** según lo que se dice.
- **Título gancho** arriba del video, **logo** y **barra de progreso**, con tu color de marca.
- **Limpieza de audio**: quita silencios y muletillas ("eh", "mmm"), reduce el ruido y nivela el volumen.
- **Textos para publicar**: título, descripción y hashtags. Puedes añadir hashtags fijos de tu marca.
- **Editor**:
  - recortar con clic en la transcripción;
  - corregir subtítulos;
  - elegir el encuadre a mano;
  - cambiar estilo y colores.
- **Exportar a Premiere**: un XML con los cortes hechos sobre tu video original, más los subtítulos en SRT.

## Mi marca
En el botón **🎨 Mi marca** subes tu logo y eliges:
- tu color de marca;
- el estilo y el formato por defecto;
- los hashtags fijos.

## IA local opcional (gratis)
Instala **Ollama** (ollama.com) y después ejecuta:

```
ollama pull qwen2.5:7b
```

Master Clip la detecta sola. Con ella elige mejor los momentos y escribe mejores títulos, ganchos, hashtags y emojis. Sin Ollama, funciona con reglas.

## Dónde se guardan los clips
- Windows: `Videos\Master Clip\proyectos`
- Mac: `Películas/Master Clip/proyectos`

## Crear los instaladores
**Windows (en este PC):**
1. Instala Inno Setup (`instalador\innosetup-6.7.4.exe`).
2. Ejecuta `instalador\CREAR_INSTALADOR.bat`.

**Windows y Mac (en la nube, gratis):**
1. Sube esta carpeta a un repositorio de GitHub.
2. Ve a **Actions → Instaladores → Run workflow**.
3. Unos 20–30 minutos después, descarga en **Artifacts**:
   - `MasterClipSetup.exe` (Windows);
   - `MasterClip-Mac-arm64.dmg` (Mac con chip M1/M2/M3/M4);
   - `MasterClip-Mac-x86_64.dmg` (Mac con Intel).

**La primera vez en Mac:** la app no está firmada por Apple, así que hay que abrirla con **clic derecho → Abrir → Abrir**. Solo se hace una vez.

## Créditos
- Tipografías Anton, Archivo Black y Poppins: licencia SIL OFL.
- Emojis: Noto Emoji de Google, licencia Apache 2.0.
- Detector de caras: YuNet de OpenCV.
