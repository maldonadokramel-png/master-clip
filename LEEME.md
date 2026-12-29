# Master Clip 3.0

Convierte un video largo en clips virales listos para Reels, TikTok, Shorts y YouTube. Es gratis y funciona en tu ordenador: Windows, Mac con chip M1–M4 y Mac con Intel.

## Cómo usarlo
1. Abre **Master Clip**:
   - En Windows aparece un ícono "M" verde junto al reloj.
   - En Mac aparece en la barra de menús, arriba.
2. Pon uno o varios videos de una de estas formas:
   - Pega uno o varios enlaces.
   - Pega la ruta de un archivo.
   - Arrástralos a la página.
3. Si quieres, escribe un tema en **Buscar momentos sobre** (por ejemplo: "presupuesto", "el alcalde").
   - Si ya sabes qué cortes quieres, pégalos en el recuadro **indicaciones** (opcional).
4. Pulsa **Crear clips**. Si pusiste varios videos, se procesan uno tras otro.
5. Cada clip tiene cuatro botones:
   - **✏️ Editar** (recorte, subtítulos, encuadre, estilo, voz y B-roll)
   - **📣 Publicar** (textos para cada red y botón para abrirla)
   - **⬇ Descargar**
   - **🎬 Premiere**
6. **📦 Kit para redes** descarga todos los clips con sus textos en un .zip.

## Funciones
- **Elige los mejores momentos** y les da una **puntuación de viralidad** de 0 a 99. Muestra barras de gancho, energía, ritmo, emoción y final, y una frase que explica la puntuación. También puede buscar por tema.
- **B-roll automático**: cuando en el clip se nombra un tema, muestra unos segundos una foto o un video de tu carpeta de B-roll que tenga ese nombre (por ejemplo `presupuesto.jpg`). Con una clave gratuita de Pexels también busca videos en internet.
- **Cortes con indicaciones** (opcional): pega un texto con los tiempos y Master Clip hace esos cortes. Antes de empezar te muestra lo que entendió. Ejemplos:
  - `Clip 1: 5:10 a 6:20 La reforma fiscal`
  - `Clip 2: 12:00 - 12:30 + 15:05 - 15:40` (une las dos partes)
  - `Del minuto 20 al 22, quita de 20:30 a 20:45`
  - `Resumir de 40:00 a 50:00 en 60 segundos`
- **Resumen con hilo**: escribes un tema y arma un solo clip con las partes del programa donde se habla de eso. Puedes revisar, mover o quitar partes antes de exportar.
- **Reacciones**: busca videos de reacción en internet (YouTube; Giphy y Pexels con clave gratuita), pega un enlace o sube los tuyos, y los pone en los clips a pantalla completa, en ventanita o en pantalla dividida. 🟢 = libre de derechos, 🟠 = puede tener dueño: tú decides si lo publicas.
- **Memes en video**: caja blanca, clásico o cartel, textos sugeridos en dominicano y efectos con sonido (zoom, temblor, congelar, momento triste, flash).
- **Voz en off con IA** (Piper, gratis y sin internet después de descargar la voz): narra el título gancho o el texto que escribas al inicio del clip, y baja el audio original mientras habla.
- **Plantillas de marca**: guarda varias marcas (logo, colores, estilo) y cambia de una a otra con un clic.
- **Actualizaciones**: avisa cuando hay una versión nueva y la instala.
- **Reencuadre inteligente**:
  - sigue a la persona que está hablando;
  - si cambia de persona, hace un corte seco;
  - si el video tiene franjas negras, las quita.
- **Formatos**: 9:16, 1:1, 4:5 y 16:9.
- **50 estilos de subtítulos** con vista previa animada. Puedes cambiar letra, tamaño y altura, y guardar tus propios estilos.
- **Tres modos**: sacar clips, poner subtítulos al video completo, o solo transcribir (TXT, SRT, VTT, Word y capítulos de YouTube).
- **Montaje**: lo mejor primero, memes que pausan el video, zooms, cambio de cámara, 2 pantallas, color, música de fondo y cierre. Los bloques se arrastran en la línea de tiempo.
- **Portadas**: 16 diseños con el mejor fotograma, tu texto y tus colores.
- **Traducir los subtítulos** a 7 idiomas (con IA).
- **Publicaciones**: calendario gratis que te avisa a la hora. Si quieres que publique solo, conecta tu cuenta de Zernio. También puede enviarte los clips a tu Telegram.
- **Continuar** un trabajo detenido o interrumpido sin repetir lo que ya hizo.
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
Pulsa el botón **IA** (arriba a la derecha) y luego **Activar IA**. Master Clip instala **Ollama** y descarga el modelo adecuado para tu ordenador:
- **qwen2.5:7b**: para PC con tarjeta NVIDIA o Mac M1–M4.
- **qwen2.5:3b**: para los demás ordenadores; es más ligero.

También puedes usar tu propia cuenta de Claude, ChatGPT, Gemini u OpenRouter: esa empresa te cobra según el uso y solo recibe el texto, nunca el video.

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
- Tipografías de Google Fonts: licencias libres SIL OFL y Apache 2.0 (están en la carpeta `fonts`).
- Emojis: Noto Emoji de Google, licencia Apache 2.0.
- Detector de caras: YuNet de OpenCV.
