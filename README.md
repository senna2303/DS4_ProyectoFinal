# Buscador de Actas · Facultad Interdisciplinaria de Ingeniería (UNISON)

Sistema en Python que recopila las actas y acuerdos en PDF publicados en el sitio de la
Facultad Interdisciplinaria de Ingeniería de la Universidad de Sonora, indexa su contenido
y permite consultarlo desde un buscador web hecho con Flask, tolerando pequeñas
diferencias de escritura.

Flujo del sistema: **registro de URLs → descarga de PDFs → indexación → búsqueda y resultados**.

## Integrantes

| Nombre completo | Usuario de GitHub |
|---|---|
| Irving Ignacio Duarte Patiño | Irvingd510 |
| Alan Francisco Félix Castillo | senna2303 |

## Requisitos e instalación

- Python 3.10 o superior (probado en Python 3.14, Windows).
- Dependencias en `requirements.txt`: `requests`, `beautifulsoup4`, `pypdf`, `Levenshtein`, `Flask`.

```powershell
git clone https://github.com/senna2303/DS4_ProyectoFinal.git
cd DS4_ProyectoFinal

python -m venv .venv
.venv\Scripts\Activate.ps1          # en Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
```

La base de datos y la carpeta de PDFs se crean solas la primera vez que se usan.

## Uso paso a paso

Todos los comandos de recopilación e indexación se ejecutan con `gestionar_scraper.py`.

### 1. Registrar las URLs a escanear

```powershell
python gestionar_scraper.py agregar "https://fi-ing.unison.mx/actas/"
python gestionar_scraper.py listar
```

Las URLs se guardan en la base de datos (tabla `fuentes`), así que se conservan entre
ejecuciones y **no hace falta modificar el código** para agregar otras. Para incorporar
nuevas actas basta con registrar otra URL y volver a ejecutar la recopilación.

### 2. Descargar los PDFs

```powershell
python gestionar_scraper.py ejecutar --profundidad 3 --pausa 0.5
```

- `--profundidad`: niveles de enlaces a seguir desde cada URL (por defecto 2; para la fuente
  inicial se recomienda 3).
- `--pausa`: segundos de espera entre peticiones (por defecto 1.0).

Al terminar muestra un resumen: páginas visitadas, PDFs descargados, omitidos y errores.
Ejecutarlo de nuevo **no descarga duplicados**: los PDFs ya registrados cuyo archivo sigue
en disco se omiten.

### 3. Indexar

```powershell
python gestionar_scraper.py indexar
```

Procesa solo los documentos pendientes. Con `--reindexar` vuelve a procesar todos.
Para ver los PDFs de los que no se pudo extraer texto:

```powershell
python gestionar_scraper.py fallidos
```

### 4. Buscar

```powershell
python app.py
```

Abrir <http://127.0.0.1:5000> y escribir la consulta. La búsqueda se hace sobre el índice
guardado; **no se vuelve a ejecutar el scraping** en cada consulta, y la información
sigue disponible después de reiniciar la aplicación.

### Actualizar con nuevas actas

```powershell
python gestionar_scraper.py ejecutar --profundidad 3 --pausa 0.5   # baja solo lo nuevo
python gestionar_scraper.py indexar                                # indexa solo lo nuevo
```

### Utilidad: limpiar descargas recientes

`limpiar_recientes.py` sirve para deshacer una descarga que trajo documentos ajenos.
Por defecto solo muestra una vista previa de lo descargado en los últimos 60 minutos:

```powershell
python limpiar_recientes.py --minutos 30          # vista previa
python limpiar_recientes.py --minutos 30 --borrar # elimina de la base y de data/pdfs
```

**Con `--borrar` se eliminan registros y archivos; úsese con cuidado.**

## Estructura del proyecto

```
app.py                  Aplicación Flask (página de búsqueda)
buscador.py             Motor de búsqueda aproximada (Levenshtein)
database.py             Conexión y esquema de SQLite
gestionar_scraper.py    Línea de comandos: agregar, listar, ejecutar, indexar, fallidos
limpiar_recientes.py    Utilidad para deshacer descargas recientes
scraper/crawler.py      Recorrido de páginas y localización de PDFs
scraper/downloader.py   Descarga segura de PDFs y registro en la base
indexer/indexador.py    Extracción de texto, fragmentación e índice
indexer/normalizador.py Normalización de texto compartida con el buscador
templates/index.html    Interfaz (Bootstrap, modo oscuro)
data/actas.db           Base de datos SQLite (no se sube a Git)
data/pdfs/              PDFs descargados (no se suben a Git)
```

## Recopilación de documentos

El crawler (`scraper/crawler.py`) recorre las páginas en anchura a partir de cada URL registrada.

**Límites para evitar ciclos y visitas innecesarias**

- Profundidad máxima configurable y tope de 200 páginas por fuente.
- Solo se siguen enlaces del mismo dominio y nunca se visita dos veces la misma página
  (se ignoran los fragmentos `#...`).
- Antes de leer los enlaces se descartan menús, encabezado, pie y barras laterales
  (`nav`, `header`, `footer`, `aside`), porque en este sitio repiten PDFs ajenos a las actas.
- Solo se siguen las páginas cuyo texto o URL contienen *acta*, *acuerdo*, *historial*,
  *sesión* o un año (por ejemplo "ACTAS 2018"). Las palabras clave están en `PALABRAS_CLAVE`.
- Pausa entre peticiones, configurable con `--pausa`. Las peticiones se identifican con un
  `User-Agent` propio.

**Manejo de errores**: una página inaccesible o una descarga fallida se cuenta como error y
el proceso continúa. Las peticiones se reintentan hasta 3 veces con espera creciente ante
errores 429 y 5xx. Los errores de disco y de base de datos también se capturan.

## Almacenamiento y control de archivos descargados

Todo se guarda en `data/actas.db` (SQLite) y `data/pdfs/`.

| Tabla | Contenido |
|---|---|
| `fuentes` | URLs registradas por el usuario (única, con bandera `activa`) |
| `documentos` | Un registro por PDF: `url_origen` (única), `texto_enlace` (nombre del acta tal como aparece publicado), `ruta_local` (única), `hash_archivo` (SHA-256), `indexado` (0 pendiente, 1 indexado, 2 sin texto o con error) y fecha de descarga |
| `fragmentos` | Texto original y normalizado de cada fragmento, con su documento y número de página |
| `errores_indexado` | PDFs cuyo texto no pudo extraerse y el motivo |

Control de archivos:

- **Sin duplicados**: un PDF se descarga solo si su URL no está en la base o si su archivo ya
  no existe en `data/pdfs/`. Si se borra un archivo a mano, la siguiente ejecución lo recupera.
- **Sin sobrescrituras**: el nombre del archivo es `<nombre-limpio>_<8 caracteres del hash de la URL>.pdf`,
  por lo que dos documentos distintos con el mismo nombre de archivo no se pisan.
- **Sin archivos a medias**: se escribe a un archivo temporal y luego se renombra.
- **Solo PDFs válidos**: se verifica que el contenido empiece con la firma `%PDF`, para no
  guardar páginas HTML de error.
- Si un PDF se vuelve a descargar, se borran sus fragmentos y se marca como pendiente para reindexarlo.

## Indexación

`indexer/indexador.py` extrae el texto de cada página con `pypdf` y lo divide en fragmentos
de 80 palabras con traslape de 20, de modo que una frase en el límite de un fragmento aparece
completa en el siguiente. Por cada fragmento se guardan:

- el **texto original**, para mostrarlo en los resultados;
- el **texto normalizado**, para comparar.

La normalización (`indexer/normalizador.py`) se aplica palabra por palabra: minúsculas, sin
acentos y sin signos de puntuación. Así "Sesión" y "sesion" son equivalentes, y cada palabra
normalizada corresponde a una palabra original, lo que permite resaltar la coincidencia en el
texto original.

La indexación es idempotente (no duplica registros) y se puede repetir sin riesgo. Los PDFs sin
texto extraíble (por ejemplo, escaneados) se marcan con `indexado = 2`, se registran en
`errores_indexado` y se listan con el comando `fallidos`.

## Criterio de similitud y ordenamiento

La lógica está en `buscador.py`:

1. La consulta se normaliza igual que los fragmentos.
2. Si la consulta normalizada aparece tal cual dentro de un fragmento, es una **coincidencia
   exacta** con puntuación 1.00.
3. Si no, se recorre el fragmento con una **ventana deslizante de palabras** (de *n−1*, *n* y
   *n+1* palabras, donde *n* es el número de palabras de la consulta) y se calcula
   `Levenshtein.ratio(consulta, ventana)` para cada una. El resultado va de 0.0 a 1.0 y
   tolera errores de escritura (por ejemplo, "consejo divicional" ≈ "consejo divisional", 94%).
   La puntuación del fragmento es la de su mejor ventana.
4. Se **descartan** los fragmentos con puntuación menor al umbral de **0.75** (`UMBRAL`).
5. **Orden**: de mayor a menor puntuación; en caso de empate, por nombre de acta y página.
6. Como los fragmentos se traslapan, la misma coincidencia no se muestra dos veces.
7. Se muestran como máximo 50 resultados (`LIMITE`), indicando el total encontrado.

Cada resultado muestra el nombre del acta (el texto del enlace de origen), la página, el
fragmento con la coincidencia resaltada y unas 20 palabras de contexto a cada lado, la
puntuación (exacta o aproximada) y un enlace al PDF original. La página informa cuando no hay
coincidencias, cuando la consulta está vacía y cuando el índice aún no se ha creado.

## Extras implementados

- Interfaz con Bootstrap 5 en modo oscuro, adaptable a móviles, con indicador y barra de similitud
  (coincidencia exacta o aproximada), resumen del índice y un indicador de carga mientras se busca.
- Resaltado de la coincidencia dentro del texto original.
- Reintentos con espera creciente y escritura atómica de PDFs.
- Reporte de PDFs sin texto extraíble (`fallidos`).
- Utilidad `limpiar_recientes.py` para deshacer descargas.

## Limitaciones conocidas

- **PDFs escaneados**: no hay OCR, así que los documentos que son imágenes no se pueden
  buscar. En la última indexación, 56 de 455 documentos quedaron sin texto, la mayoría actas
  y sesiones de 2023 a 2026. Quedan listados con `fallidos`. El OCR sería una mejora futura.
- **Velocidad**: con unos 19,700 fragmentos, una búsqueda tarda entre 3 y 4 segundos, porque
  compara la consulta contra todas las ventanas de todos los fragmentos.
- **Documentos repetidos**: algunas actas se publican dos veces con el mismo contenido
  (por ejemplo, ACTA 100 y ACTA 100-1) y aparecen duplicadas en los resultados.
- **Nombres de actas**: se toman del texto del enlace; en algunas páginas es solo un número
  (por ejemplo, "001").
- **Dependencia del sitio**: el filtro de páginas relevantes está pensado para la estructura
  actual del sitio de la facultad. Otro sitio puede requerir ajustar las palabras clave.
- Solo se descargan archivos cuya URL termina en `.pdf`.
- La interfaz carga Bootstrap, los iconos y la fuente Inter desde un CDN, por lo que necesita
  conexión a internet para verse con estilos; el buscador en sí funciona sin conexión.
- El servidor de Flask es el de desarrollo; no está pensado para producción.
