# LBD Flightcase Maker

Programa de escritorio (Python + PySide6 + OpenGL) para diseñar y fabricar flightcases a medida con las reglas de construcción del taller: placa de 10 mm, ángulo 32x32, perfil híbrido, refuerzos, tapas, bandejas, base de ruedas, herrajes del catálogo, interiores con espuma, cajones y rack 19". Lee y guarda los proyectos `.scad` del generador de OpenSCAD y arma el paquete de producción sin tener OpenSCAD instalado.

![El Taller](captura-taller.png)

---

## Funciones

- **Medidas interiores o exteriores** (sección Medidas): elegís si cargás las medidas por dentro o por fuera (sin ruedas), y las mismas casillas muestran Ancho y Largo, el Alto total con un **candado**, y el alto del cuerpo y de la tapa. Debajo se ve la otra medida. Al cargar exteriores se calculan las interiores con las paredes, el aluminio y la espuma del armado elegido. Con el candado cerrado, al cambiar el cuerpo o la tapa el otro se ajusta y el alto total queda igual; abierto, el alto total crece o se achica. El `.scad` sigue guardando las interiores.
- **Interior de placa a placa o de metal a metal** (`medida_interior`): los perfiles de cierre y el perfil híbrido tienen una pata por dentro de la placa que se come un poco de la boca. De placa a placa (como siempre), la app avisa si un equipo no pasa entre las patas; de metal a metal, el case crece lo justo (la pata sale del catálogo, dato `pata_int`, o de `cierre_pata_int` / `hibrido_pata_int`). Con perfil híbrido crecen también los altos.
- **Fórmulas** (Medidas → Fórmulas): medidas que se calculan a partir de otras, como en una planilla. Cada fila es un nombre y una fórmula: si el nombre es un parámetro del case (`int_alto_cuerpo`, `int_alto_tapa`, `ruedas`…) ese campo toma el valor y queda bloqueado (al pasar el mouse dice la fórmula); si no, es una variable propia para usar en las otras (`alto_equipo = 88`, `int_alto_cuerpo = alto_equipo + 2 * 15`). Se puede usar + − × ÷ y `^`, coma decimal, paréntesis, `min`, `max`, `round`, `ceil`, `floor`, `abs`, `sqrt`, comparaciones y `a if condición else b`. El orden de las filas no importa. Para separar los datos de una función conviene dejar un espacio después de la coma (`min(600, 800)`), así no se confunde con la coma decimal; si una fórmula tiene un error o se usa a sí misma en círculo, aparece un aviso y no se aplica. Debajo de la tabla se ve lo que dio cada una. Se guardan en el `.scad` como `formulas`.
- **Editor del case**: todos los parámetros del generador, agrupados como en `flightcase.scad`, con su explicación al pasar el mouse. Paneles, perfiles, herrajes y avisos se recalculan al instante.
- **Tipos de case** en ocho grupos (Estándar, Broadcast, Clamshell, Apertura frontal, Racks, Anvils del taller, Tapas slam y Especiales), cada uno con su armado: dónde se parte la tapa, cómo se juntan los perfiles y qué medidas van atadas. Más tus estilos propios guardados.
- **Interiores**: espuma en capas con calados rectangulares, redondos o con el contorno de un dibujo, huecos para los dedos, cajones, rack 19" y chequeos de choques.
- **Ruedas a elección**: giratorias, fijas, con freno o freno total de 75 a 150 mm (2 giratorias con freno + 2 fijas para que el case vaya derecho), **cazoletas** embutidas en el piso que bajan el case, o **base suelta** (wheel board) con marco de ángulo donde se apoya el case sin perforar el piso.
- **Piezas sueltas desde el 3D**: un clic en un esquinero, un ángulo o un panel lo elige (queda resaltado) y abajo de la vista aparece un cuadro para cambiar esa pieza sola: otro modelo del catálogo (por ejemplo cantoneras apilables sólo en las 4 puntas de la tapa), otro color, o sacarla. «Cambiar» aplica lo mismo a las de la tapa, a las del otro lado o a todas. En un panel se elige la placa y el color. Los ángulos que llegan a un esquinero más grande o más chico se cortan a su medida, y la lista de corte, los herrajes, los remaches, las perforaciones del DXF, los planos, el peso y el STEP siguen a cada pieza. Queda guardado en el `.scad` como `piezas` (Herrajes → Piezas sueltas).
- **Herrajes a mano** en cada cara, en 2D, con imán, y placas de logo desde `.svg` / `.dxf`. Los que pone la app también se mueven, se giran, se reemplazan o se eliminan.
- **Paneles de conexión y energía**: conectores en cualquier cara (powerCON y powerCON TRUE1, XLR de 3 y 5 polos, etherCON, speakON, USB, BNC, tapa ciega, entrada IEC C14, salida IEC C13, toma Schuko y pasacables), uno por uno o varios en fila con **Panel de conexiones…**. Cada uno sale con su calado y los agujeros de los tornillos en el DXF, la brida y el cuerpo en la vista 3D, los tornillos en la lista y su peso.
- **Mis cases** (`Ctrl+Shift+O` o el botón **Mis cases…**): tus proyectos guardados con miniatura, nombre, medidas exteriores y fecha. Se buscan por nombre, carpeta, medidas o material, se ordenan por fecha, nombre o tamaño, y se abren, duplican, renombran o mandan a la papelera. Lista los `.scad` de la carpeta de cases (por defecto `Documentos/LBD Flightcase Maker`, con dos niveles de subcarpetas) y los abiertos hace poco. Un case nuevo se guarda ahí por defecto.
- **Autoguardado, recuperación y versiones**: el case abierto se guarda solo cada 3 minutos si tiene cambios (**Archivo → Autoguardado**: 1, 3, 5 o 10 minutos, o desactivado; un case nuevo empieza a autoguardarse cuando le ponés nombre). Cada 30 segundos queda además una copia de recuperación: si la app se cierra de golpe, al volver a abrirla ofrece recuperar los cambios. Cada vez que se guarda, lo que había antes queda como versión fechada en `.versiones/<nombre del case>/` junto al archivo (una cada 10 minutos como mucho; todas las de dos días, una por día hasta los dos meses y una por mes después). **Archivo → Versiones anteriores** (`Ctrl+Alt+V`) o **Versiones…** en Mis cases las lista con medidas y qué cambió, y restaura la elegida en la ventana sin tocar el archivo. Al salir con cambios sin guardar, la app pregunta.
- **Patines y patas de mesa** (grupo Ruedas): 2 o 3 patines de madera atornillados bajo el piso, para levantar el case con zorra o autoelevador. Van a lo largo del lado más largo, libres de los esquineros, y salen en la lista de corte con sus tornillos y los agujeros en el DXF del piso. También 4 **patas de mesa** que se enroscan en soportes remachados. Los soportes pueden ir por dentro del techo de la tapa (la tapa dada vuelta queda de mesa) o bajo el piso (el case entero queda parado sobre las patas, como consola). Todo suma al peso y se ve en 3D. Las patas se pueden ocultar desde el panel Vista.
- **Pantalla de inicio** (al abrir la app, con `Ctrl+N` o el botón **Nuevo…**): ponés el nombre del proyecto y elegís un estilo de case, agrupado por familia (Estándar, Broadcast, Clamshell, Apertura frontal, Racks, Tapas slam, Especiales y tus estilos ★), con una miniatura 3D y un chip por variante. También podés ver todos los estilos juntos o usar un case guardado como **plantilla**: se copia entero en un proyecto nuevo y el original no cambia. A la derecha se ve el estilo elegido. Con nombre, el case se guarda enseguida en tu carpeta de cases y arranca el autoguardado. Desde la misma pantalla se abren *Mis cases*, un archivo, el asistente o el último case. Si no la querés al abrir la app, destildá *Mostrar esta pantalla al abrir la app*.
- **Asistente de case nuevo** (`Ctrl+Shift+N`, o **Asistente…** en la pantalla de inicio): tipo de case con su dibujo, qué va adentro (vacío, espuma con equipos o rack), medidas sugeridas a partir de los equipos (o exteriores a mano), terminaciones y un resumen antes de abrirlo en el Taller.
- **Biblioteca de equipos** (`Ctrl+B`, menú **Taller**): tus equipos con sus medidas, peso, U de rack y forma del calado, guardados una vez para cualquier case. Se buscan, se editan en la tabla y se pasan a una planilla CSV de Excel y desde ella. Las tablas de equipos de la espuma y del rack tienen **Desde la biblioteca…** y **Guardar en la biblioteca**.
- **Interfaz nueva**: tema oscuro azul, barra lateral de íconos (Medidas, Armado, Herrajes, Ruedas, Interior, Accesorios, Vista) que muestra sólo las secciones de ese grupo, botón **Panel** para esconder el panel y agrandar la vista 3D, y una barra de datos bajo la vista (medida exterior, paneles, perfiles, herrajes y avisos).
- **Fácil de usar**: el panel muestra sólo los datos que cambian algo en ese case (el botón de abajo, **Ver los … datos que no se usan**, muestra el resto). Hay un **buscador** (`Ctrl+F`): escribís «freno» o «radio» y te lleva al campo. La rueda del mouse mueve la página y nunca cambia un valor. Las opciones se eligen por su nombre, las medidas dicen «mm» y tienen límites, y si el case queda imposible de armar (un cero de menos) sale **NO CORTAR** y pregunta antes de exportar. El tamaño de la letra se cambia en **Ver → Tamaño de letra**.

![Sólo los datos que corresponden, con la medida del catálogo al lado del herraje](captura-datos-que-se-usan.png)

![Asistente: el tipo de case, con su dibujo](captura-asistente.png)

- **Vista 3D animada**: las tapas se abren girando sobre su bisagra, se ocultan con un clic, los cajones salen con su deslizador, se puede ver sólo el cuerpo o sólo las tapas y ocultar grupos de piezas (placas, aluminio, herrajes, ruedas, bandejas, equipos, espuma, cajones). Colores de case real, fondo claro y cubo de vistas para cambiar de vista con un clic.
- **Optimización de cortes** (pestaña **Placas**): las piezas acomodadas en placas enteras, cuántas comprar, aprovechamiento, retazo útil y un DXF por placa para la CNC.
- **Carga por rueda y equilibrio** (pestaña Peso): cuántos kilos tiene que aguantar cada rueda, calculado como si una no tocara el piso, dónde queda el centro de gravedad y cuánto hay que inclinar el case para que se vuelque. Avisa si las ruedas quedan justas o si se cae antes de los 10°. La carga de cada rueda se carga en el catálogo (dato `carga`, en kg).
- **Avisos con enlace**: un clic en un aviso elige el panel en el 3D y abre el dato que lo corrige.
- **Plantillas 1:1** (`Ctrl+Alt+P`): las piezas que elijas en tamaño real, con sus calados y agujeros, repartidas en hojas A4 con cruces para pegarlas y una regla para comprobar la impresión.
- **Qué medir** (`Ctrl+Alt+M`): los artículos del catálogo con medidas sin confirmar, empezando por los del case abierto y los que más usás. Se miden de a uno y quedan confirmados en tu catálogo.
- **Tanda de varios cases** (`Ctrl+Alt+T` o **Tanda y retazos…** en la pestaña Placas): elegís varios cases y cuántos de cada uno, y la app acomoda las piezas de todos en las mismas placas y barras y suma los herrajes en una sola lista de compras. Exporta los DXF por placa y por pieza, las planillas, las etiquetas y `tanda.pdf`. Cada pieza lleva el número del case adelante (`2-P3`).
- **Stock y retazos** (`Ctrl+Alt+R`, menú **Taller**): los retazos de placa, los tramos de perfil y los herrajes que tenés. La tanda los usa antes de pedir material nuevo. Con **Ya la corté** se descuenta lo usado y se suma lo que sobró (retazos de 150 mm o más de lado y tramos de 300 mm o más).
- **Paquete de producción** (`Ctrl+P`): DXF por pieza y por capa de espuma, lista de cortes y materiales en CSV, etiquetas para las piezas, `planos.pdf`, instructivo de montaje y el case en STEP para CAD. Antes de exportar elegís qué generar (queda recordado); los DXF solos salen en menos de un segundo. Una ventana muestra el avance y permite cancelar, sin trabar la app.
- **Carga del camión** (`Ctrl+Alt+G`, menú **Taller**): medís la caja del vehículo por dentro una vez y la app acomoda los cases guardados, apilando lo que se puede, con el orden de carga, el largo ocupado, el peso y su centro. Tiene en cuenta la puerta, los pasarruedas, cuánto aguanta encima cada case y qué baja primero. Se guarda en PDF para llevarlo a la carga.
- **Etiquetas para las piezas** (`etiquetas.pdf`): una por pieza, diez por hoja A4, con el número, el case, la medida, el material y un dibujo visto desde afuera con el canto del cierre en rojo.

---

## Requisitos

- Python >= 3.14
- Sistemas operativos: Windows, macOS, Linux

### Dependencias principales

- `PySide6`: interfaz de escritorio moderna basada en Qt
- `PyOpenGL`: renderizado 3D acelerado por hardware (alambre y superficies sólidas)
- `numpy`: transformaciones geométricas 3D rápidas con vectores y matrices

Para desarrollo, `pytest` (tests automáticos) está en el grupo `dev`: `uv` lo instala solo, y con pip se instala con `pip install -e . --group dev`.

---

## Primeros pasos

### Instalar en Windows o Mac (sin Python)

Los instaladores se generan solos en GitHub (*Actions → Instaladores*). Para publicar una versión: *Actions → Instaladores → Run workflow*, escribí el número (por ejemplo `0.3.8`, sin «v» ni punto adelante) y *Run workflow*. Unos 20 minutos después aparece en *Releases* con los tres instaladores, y la app instalada la ofrece sola. (Crear la Release a mano con una etiqueta `vX.Y.Z` también sirve: la app espera a que tenga los instaladores antes de avisar.) Si GitHub no consigue una Mac y falta algún instalador, *Completar instaladores* lo reintenta solo cada hora, hasta 7 días, y lo agrega a la misma versión.

- **Windows**: `LBDFlightcaseMaker-X.Y.Z-Windows-Instalador.exe`. Si aparece «Windows protegió su PC», tocá *Más información → Ejecutar de todas formas* (el instalador todavía no está firmado).
- **Mac**: `…-macOS-AppleSilicon.dmg` (M1 o más nuevo) o `…-macOS-Intel.dmg`. Arrastrá la app a Aplicaciones. La primera vez, clic derecho sobre la app → *Abrir* (todavía no está firmada por Apple).

#### Actualizaciones

La app instalada se fija sola en *Releases* al abrirse (unos segundos después, sin trabar nada) y, si hay una versión nueva, la ofrece con sus novedades: **Actualizar ahora**, **Más tarde** u **Omitir esta versión**. También está en **Ayuda → Buscar actualizaciones…** (en Mac, en el menú de la app), y ahí se puede apagar **Buscar actualizaciones al abrir**. Sin internet no avisa nada.

«Actualizar ahora» baja el instalador que corresponde a la computadora, pregunta si guardar el case si tiene cambios, cierra la app, instala la versión nueva y la vuelve a abrir:

- **Windows**: corre el instalador en silencio (se ve solo la barra de progreso). Windows pide permiso de administrador porque la app está en *Archivos de programa*; si se le dice que no, vuelve a abrir la versión de antes. Como el archivo lo baja la propia app, no aparece el aviso de SmartScreen.
- **Mac**: reemplaza la app en la carpeta donde está y la abre. Hace falta usarla desde *Aplicaciones*: si se abrió desde el `.dmg` o desde Descargas, abre el `.dmg` nuevo para arrastrarla a mano. Lo que baja la app no queda en cuarentena, así que Gatekeeper no vuelve a pedir el clic derecho → *Abrir*.

Al correr desde el código no se busca sola (la versión es la de `pyproject.toml`); desde el menú ofrece abrir la página de la versión.

Los estilos de case propios se guardan en tu carpeta de usuario (`%APPDATA%\FlightcaseCalculator` en Windows, `~/Library/Application Support/FlightcaseCalculator` en Mac), así que no se pierden al actualizar.

### 1. Instalación para desarrollo

Cloná o descargá el repositorio e instalá las dependencias:

```bash
# Con uv (recomendado)
uv sync

# O con pip
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate

pip install -e .
```

### 2. Ejecutar la aplicación

- **Acceso directo en Windows**: hacé doble clic en `run.cmd` o ejecutá:
  ```cmd
  run.cmd
  ```
- **Desde la terminal**:
  ```bash
  python main.py
  # o con uv
  uv run python main.py
  ```

### 3. Ejecutar los tests

Para correr todos los tests:

```bash
uv run pytest
# o con el entorno virtual activado (después de pip install -e . --group dev):
pytest
```

En GitHub corren solos en cada PR y en cada cambio a main (`.github/workflows/tests.yml`).

---

## Reglas del taller (proyectos OpenSCAD)

`flightcase/taller/` tiene en Python las reglas de construcción del generador de OpenSCAD del taller (placa de 10 mm, ángulo 32x32, perfil híbrido, refuerzos, tapas, cubiertas, bandejas, base de ruedas, catálogo FR Sistemas / Adam Hall), más los interiores (espuma, cajones, rack 19"). En la ventana del Taller se editan todos los parámetros del generador (agrupados como en `flightcase.scad`, con su explicación al pasar el mouse) y se ven al instante los paneles, perfiles, herrajes y avisos; desde ahí se abre y se guarda el `.scad` y se exporta el paquete. También, con **Archivo → Paquete del taller desde un .scad sin abrirlo** (`Ctrl+T`) se toma un proyecto `.scad` (por ejemplo `mi_case.scad`) y se genera, sin tener OpenSCAD instalado:

- `dxf/*.dxf`: un DXF por pieza distinta, con calados (capa 0), rebajes (capa `REBAJE`) y los agujeros de remaches (`PERFORACIONES`) y tornillos (`TORNILLOS`)
- `dxf/placas/*.dxf`: un DXF por placa entera con las piezas ya acomodadas (ver **Placas** abajo)
- `lista_cortes.csv`, `placas.csv` y `materiales.csv` (separador `;`, se abren directo en Excel)
- `planos.pdf`: piezas acotadas, aprovechamiento de placas, cortes de perfiles (cada tramo numerado T1, T2…, dibujado con el ángulo de sus dos puntas y cuántos van en espejo; las barras llevan el mismo número) y materiales
- `instructivo_montaje.pdf`: perspectiva explotada y pasos de armado con sus láminas 3D (`montaje/*.png`, dibujadas por la app; el aluminio y los herrajes van simplificados)
- `case_3d.step`: el case armado en 3D para abrir en Fusion, SolidWorks o FreeCAD (ver abajo)

Antes de exportar, la app controla que no haya un dato mal cargado y que ningún calado se salga de su placa. Si la carpeta ya tenía un paquete, los DXF que ya no corresponden pasan a `anteriores/`, para no cortar una pieza vieja.

### Placas: optimización de cortes

La pestaña **Placas** del Taller acomoda todas las piezas del pedido (todos los cases de **Cantidad de cases**, separadas por material) en placas enteras con el kerf y el margen de **Corte y compra**. Prueba varias formas de acomodarlas y se queda con la que usa menos placas y deja el retazo más grande. Arriba dice cuántas placas comprar, el aprovechamiento y el retazo libre más grande (marcado en verde en el dibujo). **Girar piezas** deja rotarlas 90° para aprovechar mejor; apagalo si la placa tiene veta o dibujo.

**Guardar DXF de las placas…** escribe un DXF por placa con cada pieza en su lugar, lista para la router CNC: borde de la placa en la capa `PLACA`, contornos y calados pasantes en `0`, rebajes en `REBAJE`, marcas de herrajes en `MARCA`, logos en `GRABADO`, agujeros de remaches en `PERFORACIONES`, tornillos en `TORNILLOS` y el número de pieza en `TEXTO` (para apagar en el CAM). También va `placas.csv` con las piezas de cada placa. Lo mismo sale en el paquete de producción.

**Perforaciones.** Los agujeros de remaches salen como círculos con el diámetro de la mecha (remache + 0,1 mm) en la capa `PERFORACIONES`, para taladrarlos en la CNC o apagarlos si se perforan a mano: las filas de los ángulos de las aristas (en el medio del ala) y de los aros de cierre, con la misma cantidad que la lista de materiales (`remache_paso`); las patas de los esquineros; y alrededor de cierres, bisagras (también la de piano), manijas, cazoletas, platos y placas de logo, incluidos los herrajes puestos a mano. Los remaches del perfil que tapa un herraje no se perforan. Los tornillos del marco de la base suelta van en `TORNILLOS`; los bulones de las ruedas siguen en la capa 0. Si un artículo del catálogo trae `perforaciones` (`[[dx, dy], ...]` en mm desde el centro del herraje; en cierres y bisagras `dy` se mide desde la línea de cierre, negativo del lado del cuerpo), se usan esas posiciones en lugar de las estimadas.

**Calado, agujeros y capas de cada herraje.** En el catálogo (Taller → Catálogo), cada manija, cierre, cazoleta, plato, conector o accesorio puede llevar:

- **Forma del calado**: rectangular (con su radio), redondo/ovalado, o el contorno de un dibujo `.dxf`/`.svg`. El botón **Dibujo del calado…** lo copia a tu carpeta de datos y lo encaja en el calado sin deformarlo; si el calado está parado y el dibujo acostado, lo gira.
- **Capa DXF del calado**: por ejemplo `FRESADO_6MM`, para que el CAM lo haga con otra fresa.
- **Agujeros** propios (`-20 x 15; 20 x 15`, en mm desde el centro), con su **Ø** y su **capa DXF**.

Los perfiles de tapa y los híbridos llevan además su **pata interior**, la que usa la medida de metal a metal.

En la sección **DXF para la CNC** del Taller, la tabla **Capas del DXF** cambia el nombre y el color (número de color de AutoCAD) de cualquier capa, para que coincidan con las de tu CAM: por ejemplo `PERFORACIONES → DRILL` en cian. Se aplica a los DXF por pieza y por placa.

### Mis cases

![Mis cases](captura-mis-cases.png)

Las miniaturas se dibujan con la misma vista 3D del instructivo y quedan guardadas en la carpeta de datos de la app; solo se vuelven a dibujar cuando cambia el `.scad`. **Duplicar** copia el case en la misma carpeta (los logos y contornos con ruta relativa siguen funcionando), ideal para hacer una variante. Si renombrás o borrás el case que tenés abierto, la ventana lo sigue: con el nombre nuevo, o como case sin guardar.

### Atajos del Taller

- `Ctrl+Shift+O` **Mis cases** (dentro: `Ctrl+F` buscar, `F2` renombrar, `Ctrl+D` duplicar, `Supr` borrar, doble clic abre)
- `Ctrl+Alt+V` **Versiones anteriores** del case abierto
- `Ctrl+N` nuevo case, `Ctrl+O` abrir `.scad`, `Ctrl+S` guardar (sin preguntar si ya tiene archivo), `Ctrl+Shift+S` guardar como
- `Ctrl+Shift+N` case nuevo con el asistente, `Ctrl+B` biblioteca de equipos
- `Ctrl+P` exportar el paquete del taller (planos, DXF, instructivo)
- `Ctrl+Shift+P` (o **Exportar ▾ → Planos**) guarda sólo `planos.pdf`, igual que el que armaba el generador de OpenSCAD: resumen con el render en el color de la placa, perspectiva explotada, perfil de cierre, detalle de la junta, cubierta removible, cada pieza acotada, placas, perfiles y materiales
- `Ctrl+Z` deshacer y `Ctrl+Y` (o `Ctrl+Shift+Z`) rehacer cualquier cambio del case: medidas, armado, estilo, herrajes a mano, interior. El menú **Editar** dice qué se va a deshacer; el historial guarda los últimos 200 pasos y empieza de cero al abrir otro proyecto
- Al abrir la app se vuelve a cargar el último `.scad` que usaste, y la barra de estado muestra medidas, paneles, material y avisos del case

### Fórmulas

![Fórmulas: el alto del cuerpo y de la tapa salen del alto del equipo](captura-formulas.png)

En el ejemplo, el cuerpo es el alto del equipo más 15 mm de espuma arriba y abajo, la tapa es un tercio del cuerpo (60 mm como mínimo) y las ruedas se ponen solas si el case pasa de 500 mm de ancho. Los campos calculados (Alto, Alto de cuerpo, Alto de tapa) quedan en gris.

### Pantalla de inicio

![Pantalla de inicio](captura-inicio.png)

Las miniaturas de los estilos incluidos están en `flightcase/resources/estilos`. Si agregás o cambiás un estilo en `taller_estilos.json`, rehacelas con `python tools/generar_miniaturas_estilos.py`. Las de tus estilos propios y las de las plantillas se dibujan solas la primera vez.

### Vista 3D

![Tapa delantera abierta y cajones afuera](captura-vista-cajones.png)

El botón **Vista** de la barra lateral abre el panel de la vista:

- **Mostrar**: todo el case, sólo el cuerpo o sólo las tapas.
- **Tapas**: cada tapa con **Abrir** (gira sobre su bisagra, con animación) y **Ocultar**. La tapa de arriba de un case parado abre hacia atrás; la delantera de un rack frontal sube como un alero. Los mismos botones están arriba a la derecha de la vista 3D. **Ver el interior** abre la primera tapa (se marca solo al cargar el primer interior).
- **Cajones**: un deslizador por cajón para sacarlo con su corredera, y **Sacar todos** / **Guardar todos**.
- **Ocultar**: placas, perfiles de aluminio, herrajes, ruedas y pies, bandejas, equipos y rack, espuma y cajones. Lo que está oculto aparece abajo, en la barra de datos.
- **Aspecto**: colores de case real (placa del color del proyecto, negra si es negra, aluminio y herrajes cromados) o los colores técnicos de antes, fondo claro, grilla del piso y cubo de vistas.

![Tapa delantera oculta y cajones a medio salir](captura-tapa-oculta.png)

![Fondo claro, sin herrajes](captura-fondo-claro.png)

**Acotar y medir**:

- **Cotas** (botón con la cota ↔): ancho, fondo y alto por fuera del case (sin ruedas) y el alto de cada tapa cerrada, dibujadas al costado del case.
- **Medir** (botón de la regla): clic en dos puntos del case y muestra la distancia y cuánto cambia en X, Y y Z. El punto se engancha a la esquina o vértice más cercano al mouse (se marca en celeste antes de hacer clic). Un tercer clic empieza otra medida; `Esc` la borra.

![Cotas y una medida](captura-medir.png)

El **cubo de vistas** (arriba a la derecha) gira con el case y cada cara lleva su nombre pegado en perspectiva (FRENTE, DERECHA, ARRIBA…). Un clic en una cara cambia a esa vista.

La barra de arriba de la vista tiene: acercar y alejar, qué hace el botón izquierdo del mouse (girar alrededor del case, **mano** para mover la imagen, o zoom arrastrando hacia arriba y abajo), girar 90°, vistas (isométrica, frente, atrás, lados, arriba, abajo), encuadrar, perspectiva, cotas, medir y ejes. Los íconos de toda la app son del set [Tabler Icons](https://tabler.io/icons) (licencia MIT, en `flightcase/resources/iconos`). Además:

- Rueda del mouse: zoom hacia donde está el puntero. Botón derecho o rueda apretada: mover. Doble clic: encuadrar.
- Teclado (con la vista seleccionada): flechas giran de a 5°, Mayús + flechas mueven, `+` y `-` hacen zoom, `Inicio` o `F` encuadran.

**Cambiar una pieza sola**: clic en la pieza (sin arrastrar). Clic en el vacío o `✕` cierra el cuadro.

**Cambiar un herraje desde el 3D**: clic (izquierdo o derecho) en cualquier manija, cierre, bisagra, rueda, pie o herraje puesto a mano. El cuadro de abajo lo corre con X e Y, lo gira, copia, espeja, quita o cambia por otro del catálogo, y **Ver la cara en 2D** lo abre en «Herrajes a mano». Para agregar uno, clic en el panel donde va, elegir el artículo y **Agregar herraje**: queda centrado en el punto del clic.

**Ocultar una pieza sola**: clic en la pieza y **Ocultar**, para ver qué hay debajo. Lo oculto se nombra abajo, en la barra de datos, y **Mostrar** lo vuelve a dibujar. Es sólo de la vista: no cambia el case, la lista ni los planos.

![Esquineros apilables negros sólo arriba, la tapa en rojo](captura-piezas-sueltas.png)

### Pasar todo a otra computadora

**Archivo → Guardar todo para otra computadora** junta en un solo `.zip` el catálogo con sus modelos 3D y dibujos, los estilos propios, las configuraciones por sección, la biblioteca de equipos con sus contornos, el stock, los vehículos y los cases de «Mis cases» con los logos que usan. En la otra computadora, **Archivo → Traer todo de otra computadora** lo abre y deja elegir qué traer. Lo elegido reemplaza lo que había, que antes se guarda en otro `.zip` para poder volver atrás; los cases se agregan sin pisar ninguno.

### Ícono de la app

Sale de `packaging/icono/icono.svg`. Si lo cambiás, regenerá el `.ico` (Windows), el `.icns` (Mac) y el `.png` de la ventana con `python tools/generar_icono.py`.

### Estilos de case y herrajes del catálogo

Arriba de la pestaña Taller, **Estilo de case** aplica una forma de armado sobre las medidas que ya cargaste, sin tocar el interior ni los herrajes puestos a mano: baúl con tapa suelta, con tapa abisagrada o con base de ruedas, case de mano con pies, clamshell de dos mitades, bisagra de piano, tapa arriba y abajo, racks 19" (tapa adelante, adelante y atrás, con tapas de acceso o con cubierta que sale entera), case acostado con tapas a los costados y case liviano con perfil híbrido. Los estilos con base de ruedas la calculan solos (10 mm más chica que la planta del cuerpo, fenólico de 18 mm). Con **Guardar como estilo…** guardás cómo está armado tu case (todo menos medidas e interior) para usarlo en otros proyectos; los estilos propios van a tu carpeta de datos y aparecen con ★. El estilo se guarda con el case: al abrirlo de nuevo, la lista muestra cuál tiene.

Si querés guardar **una sola parte** del armado, cada sección del panel (Placa, Ruedas, Cierres mariposa, Interior: equipos y espuma…) tiene a la derecha del título un botón **Guardar / cargar ▾**. *Guardar esta sección…* guarda con un nombre los valores de esa sección y nada más; *Cargar «…»* los pone en el case que tengas abierto sin tocar el resto (se deshace con Ctrl+Z). Las medidas nunca entran, y las listas del case (equipos, cajones, bandejas, equipos del rack, piezas extra) sólo si decís que sí al guardar. Se guardan en tu carpeta de datos (`taller_configuraciones.json`).

Los tipos de case vienen en ocho grupos, con nombres en español:

![Tipos de case en la pantalla de inicio](captura-tipos-de-case.png)

| Grupo | Tipos |
|---|---|
| Estándar | Baúl con tapa suelta, tapa baja, baúl 50/50, tapa lidmaker, piso basemaker, lidmaker y basemaker, tapa abisagrada, base de ruedas, baúl plegable, case de mano, bisagra de piano, híbrido liviano |
| Broadcast | Producción (rack adelante y atrás, tapas de acceso arriba), trasera cerrada con cubierta, trasera cerrada con paneles |
| Clamshell | Clamshell, clamshell izquierda/derecha, tapa arriba y abajo, acostado con dos tapas |
| Apertura frontal | Tapa adelante, puerta doble, puertas dobles y tapa arriba, tapa adelante y arriba, bandejas euro |
| Racks | Una tapa, dos tapas, puertas, tapas de acceso, cubierta, rack de audio, rack D-Snake, inclinado para mezcladora, rack slam, funda de rack |
| Anvils del taller | Tablero Absen con ruedas, Absen sin ruedas, tablero eléctrico, accesorios eléctricos |
| Tapas slam | Baúl HD con tapa slam, tapa slam doble, tapa slam adelante, adelante y atrás |
| Especiales | Case partido con tapas partidas, rack para mezcladora 2, base de ruedas suelta (castor board), baúl para guitarras |

- **Rack de audio, rack D-Snake y anvils del taller**: son los cases del generador de OpenSCAD. Al empezar un proyecto desde la pantalla de inicio salen con sus medidas; elegidos en el Taller se arman sobre las medidas del proyecto.
- **Tapas slam** (`forma = slam`): tapas y puertas planas a ras, en un marco de perfil slam a inglete, con bisagra de piano y cierres slam embutidos (calado en la tapa y contragancho en el marco). Caras: arriba, adelante, adelante y atrás, o arriba y adelante; con dos hojas, la primera se traba con pasadores y lleva el tope donde cierra la segunda.
- **Lidmaker y basemaker**: con `tapa_plana = lidmaker` la tapa de arriba va suelta en un marco de perfil lidmaker y la traban cierres mariposa en las paredes, sin bisagras. Con `basemaker` el piso va encastrado en un marco de perfil basemaker, sin ángulos abajo.
- **Rack para mezcladora 2**: el rack inclinado con `incl_rack_frente` U de rack 19" adelante, bajo la pendiente (boca calada en el frente y rieles detrás).
- **Base de ruedas suelta** (`forma = tabla`): una tabla con cuatro ruedas y un borde de ángulo alrededor donde apoyan los cases; las medidas interiores son la planta de lo que va arriba.
- **Baúl para guitarras**: case parado con tapa adelante y cuatro guitarras de pie entre tabiques de espuma; las medidas de cada guitarra se ajustan en la tabla de equipos.

En cada sección, arriba de sus medidas, el herraje (placa, ángulo, perfiles de cierre, esquineros, cierres, manijas, ruedas, bisagras, topes, pies, espuma, remaches…) se elige de una lista con número y nombre, filtrada por tipo; las medidas que trae el artículo quedan fijas, con «según catálogo» al lado; se puede escribir parte del nombre para buscar. Los artículos con * tienen medidas estimadas. En **Otros accesorios → extras** se agregan, en una tabla, artículos del catálogo para la lista de compras (asas telescópicas, argollas, tornillería, carátulas de rack…) con su cantidad.

### Foto de la vista 3D y hoja del case

El botón de la **cámara** en la barra de la vista 3D saca una foto de la vista tal como se ve (ángulo, zoom, tapas abiertas o cajones afuera, cotas), sin el fondo, la grilla, los ejes ni el cubo de vistas:

- **Copiar imagen** (`Ctrl+Shift+C`, también en **Editar**): queda en el portapapeles como PNG transparente y, para los programas que no entienden la transparencia, sobre blanco. Se pega con `Ctrl+V` en Word, PowerPoint, WhatsApp, etc.
- **Guardar imagen PNG (sin fondo)** (`Ctrl+Alt+I`, también en **Archivo**): el mismo PNG con fondo transparente, recortado al case.
- **Hoja del case (PDF)** (`Ctrl+Alt+H`, también en **Archivo**): una hoja A4 con la foto de la vista 3D, los datos del case (medidas exteriores, interiores y totales, placa, color y peso) y las seis vistas de los lados (frente, atrás, izquierda, derecha, arriba y abajo), todas a la misma escala y acotadas con la medida total, herrajes y ruedas incluidos. Para fabricar siguen estando los planos (`Ctrl+Shift+P`).

OpenGL no entrega la transparencia, así que la foto se dibuja dos veces, sobre negro y sobre blanco, y de la diferencia sale cuánto tapa cada píxel (los bordes suavizados quedan bien sobre cualquier fondo). Si la placa de video no deja leer la imagen, se dibuja por software con el mismo ángulo.

### Exportar a STEP

Con **Exportar ▾ → Modelo 3D (STEP)** (o **Archivo → Exportar a STEP**, `Ctrl+Alt+S`) se guarda el case armado, con las tapas cerradas, como un ensamble STEP (AP214, en milímetros). Cada pieza es un sólido de caras planas con su nombre y su color: los paneles con sus calados pasantes, los aros y ángulos de aluminio, los esquineros, cierres, manijas y ruedas (simplificados, igual que en la vista 3D) y el interior (equipos, espuma con sus bolsillos, cajones y rack). El archivo lo escribe la app directamente, sin librerías de CAD; los tests lo validan con OpenCASCADE (el motor de FreeCAD) cuando está instalado.

### Interiores

En las secciones **Interior** de la pestaña Taller se carga lo que va adentro, en tablas (las medidas en mm, desde el costado izquierdo, el frente del cuerpo y el piso interior):

- **Equipos**: medidas, peso y posición de cada cosa que va en el case.
- **Espuma**: bloques que se cortan en capas del espesor de la plancha; cada equipo que cae en un bloque lleva su calado (con holgura) desde la cara abierta hasta el fondo del equipo. Si el fondo cae dentro de una capa, esa capa lleva un rebaje. Sale un DXF por capa (`dxf/espuma/`) y `espuma.csv`; la espuma de la tapa abre hacia el cuerpo.
- **Contorno desde una foto** (`Ctrl+Alt+F`, menú **Taller**): apoyá el equipo en una hoja blanca A4 o A3, sacale una foto desde arriba y la app encuentra la hoja, corrige la perspectiva y saca el contorno en mm. Se agrega a los equipos del case o se guarda en `.dxf` / `.svg`. La foto agranda un poco lo que está más alto que la hoja: cargá el lado largo medido para corregirlo.
- **Forma de cada calado** (columnas *Forma en la espuma*, *Radio* y *Dedos* de la tabla de equipos): rectángulo, **redondo** (micrófonos, tachos, focos) o el **contorno de un dibujo** `.dxf` / `.svg` del equipo, que se encaja en su ancho y fondo. Las esquinas se redondean con el radio de la fresa (`espuma_radio`, o uno por equipo) y se pueden agregar **huecos para los dedos** en uno o los dos lados largos (`espuma_dedo_ancho`, `espuma_dedo_largo`). Los calados con forma salen en el DXF de cada capa como polilíneas cerradas (en la capa 0 si son pasantes, en REBAJE si no), en los planos con su dibujo y en la vista 3D y el STEP en escalones; el peso de la espuma descuenta el área real.
- **Cajones** (cases frontales): frente, laterales, trasera y piso con correderas telescópicas (12,7 mm por lado; la corredera más larga que entra si no se indica). Las piezas pasan a la lista de cortes, los DXF y las placas.
- **Forro por cara** (sección *Interior: forro por cara*): alfombra o espuma pegada adentro, eligiendo cara por cara (piso, frente, trasera, laterales) o un grupo entero; la tapa va aparte (su cara y sus paredes). Las medidas interiores siguen siendo el espacio útil y el case crece lo que mide el forro de cada cara. Las piezas se cortan para armarse así: el piso a todo el interior, frente y trasera a todo el ancho y los laterales entre ellos (en la tapa, el techo entero y las paredes debajo), con los huecos de manijas, cierres embutidos, cazoletas y platos. Salen en la lista de cortes, en DXF (vistas desde adentro), acomodadas en planchas de espuma o trozos de rollo de alfombra (`forro_espuma_plancha`, `forro_alfombra_plancha`), en la compra con el adhesivo, en la vista 3D y el STEP, y con su paso en el instructivo.
- **Rack 19"** (frontal: rieles verticales; vertical: rack de tapa superior): rieles, suplementos si el interior es más ancho, equipos por U, carátulas ciegas para las unidades libres, tuercas enjauladas y tornillos.
- **Chequeos**: piezas que se salen del interior o del cuerpo, choques entre equipos, bandejas, cajones, rieles y espuma, fondo del rack con lugar para cables, perillas contra la tapa, equipos pesados sin soporte trasero, paredes y fondo mínimos de la espuma.

En el paquete, `planos.pdf` suma hojas del interior (vista 3D con las tapas abiertas, la espuma capa por capa con calados y rebajes, el rack de frente con sus U y los frentes de los cajones) y el instructivo suma los pasos de montaje del rack, cada cajón y la espuma.

La pestaña **Lista del interior** resume el espacio útil y el peso, y en la **Vista 3D** la casilla *Ver el interior* abre las tapas. Los parámetros se guardan en el mismo `.scad` (OpenSCAD los ignora).

### Herrajes a mano

La pestaña **Herrajes a mano** muestra cada cara del case en 2D, vista desde afuera y derecha (como queda parado en uso), con los paneles, el aluminio (ángulos, perfiles de cierre, esquineros), la junta de cierre de la tapa y los herrajes automáticos en gris. Ahí se agregan herrajes del catálogo (manijas, cierres, bisagras, topes, pies, ruedas, platos, extras), piezas propias con nombre y medida, y **placas de logo** a partir de un dibujo `.svg` o `.dxf` (remachadas o grabadas). Cada herraje se arrastra con el mouse o se ubica exacto con X/Y (centro, desde el borde izquierdo y desde abajo); se gira, se voltea, se copia, se espeja a la cara opuesta o se reemplaza por otro del catálogo. Al arrastrar, el imán lo pega a la junta de cierre, al borde del aluminio, a los ejes de la cara y a los otros herrajes (Alt lo suelta); las flechas lo mueven de a 1 mm (Mayús: 10 mm). Los cierres y bisagras se centran solos sobre la junta y se marcan en el cuerpo y en la tapa.

- **Medir desde**: X e Y ubican el centro del herraje, su borde izquierdo y de abajo, o el borde de su calado (lo que se marca en la placa). Las cotas del dibujo siguen esa elección.
- **Alinear**: centra el herraje en su placa a lo ancho o a lo alto, lo pone a la altura o en la vertical de otro, o reparte parejo todos los de su clase entre los dos de las puntas.
- **Espejar la cara entera**: deja la cara de enfrente simétrica a ésta. Reemplaza los herrajes a mano que tenía y corre o elimina los de la app igual que sus pares. Se puede deshacer.

### Artículos libres y notas en la lista

En **Accesorios** se cargan los **artículos que no están en el catálogo** (cinta, pegamento, un candado) con su cantidad, peso y detalle, y las **notas de la lista**. Salen en la Lista de herrajes, en `materiales.csv` y en la hoja de materiales de `planos.pdf`; el peso se suma al del case y los artículos entran en la tanda y el stock.

En los tipos especiales (rack inclinado, funda, plegable, tapas slam y base de ruedas) cada panel es una cara: también se ponen herrajes a mano, se mueven o eliminan los automáticos y se elige otra placa por panel. Los cierres que se agregan a mano ahí quedan como pieza de superficie, sin su contraparte en la tapa.

### Ruedas de canto

**Ruedas → Ruedas de canto** pone un par en una arista de abajo (atrás, adelante o a un lado) para inclinar el case y llevarlo rodando. Las embutidas llevan una muesca en los dos paneles de la arista, que sale en el DXF y en los planos. La medida de la muesca está en el catálogo; si el fabricante no la publica, la app avisa y no corta nada hasta que la cargues.

Con 1 en **En lugar del esquinero**, cada rueda va en la punta y saca el esquinero de ahí. La app no corta la placa en esa esquina: el recorte se marca con la rueda. Si en **Ruedas** se elige una rueda de canto o de esquina como rueda del case, van cuatro: un par adelante y otro atrás.

### Tiras de madera

**Ruedas → Tiras de madera** pone hasta 3 tablas por fuera de una cara. Con ruedas en esa cara, se ubican solas debajo de ellas, el case queda más alto y los bulones, más largos. Cada tira llega hasta el aluminio y sale en la lista de corte, con sus tornillos, y dibujada en el plano de la placa.


Lo que se pone a mano sale en los calados de los paneles y sus DXF (marcas en la capa `MARCA`, logos grabados en `GRABADO`), la lista de herrajes y materiales (con sus remaches), la vista 3D, `planos.pdf` (en azul, con el centro acotado) y un paso del instructivo. Se guarda en el `.scad` como `herrajes_manuales = [[ref, cara, x, y, giro, espejo, ancho, alto, archivo, modo], ...]`; la app avisa si un herraje pisa el aluminio, se sale del panel o choca con otro calado.

**Mover o eliminar los automáticos.** Los herrajes que pone la app (en gris: manijas, cierres, bisagras, ruedas, pies, platos de apilado y cierres de la tapa de acceso) se eligen, se arrastran y se ubican con X/Y igual que los puestos a mano, y se eliminan con **Quitar** o Supr. Los movidos quedan en verde y los eliminados, con una cruz roja punteada. **Volver a lo calculado** deja el elegido donde lo pone la app y **Restaurar todos** hace lo mismo con todos los del case. Los cierres y bisagras sólo se corren a lo largo de su junta. **Girar** da un cuarto de vuelta a una manija, **Espejar** repite el cambio en el herraje de la cara de enfrente y **Reemplazar** saca el automático y pone en su lugar el artículo elegido arriba, como herraje a mano (no en ruedas con base o cazoleta). Se guarda como `herrajes_auto = [[herraje, dx, dy, eliminado, girado], ...]`: es el corrimiento en mm desde la posición calculada, así que si cambia la medida del case la app reubica el herraje y le suma lo mismo. No se aplica en racks inclinados, fundas, baúles plegables, tapas slam ni tablas con ruedas.

### Paneles de conexión y energía

![Panel de conexiones en el frente del case](captura-conexiones.png)

Los conectores están en el catálogo, en la categoría **Conectores y energía**, y se ponen como cualquier herraje a mano. El botón **Panel de conexiones…** de la pestaña *Herrajes a mano* pide cuántos de cada uno van y los pone en fila (o en columna) con la separación elegida entre las bridas, centrados en el herraje elegido o en el centro de la cara. Después se mueven uno por uno.

![Los mismos conectores en la cara, en 2D](captura-conexiones-2d.png)

- **Conectores D** (powerCON, TRUE1, XLR, etherCON, speakON, USB, BNC, tapa ciega): calado redondo de Ø24 mm, brida de 26 x 31 mm y dos tornillos M3 en diagonal (19 x 24 mm), como los de Neutrik.
- **IEC C14** a presión (calado de 27,5 x 20 mm, sin tornillos), **IEC C13** con dos tornillos, **toma Schuko** de panel con cuatro tornillos y **pasacables** con cepillo.
- Las medidas de los que no son D son aproximadas (quedan *sin verificar* en el catálogo): medí el tuyo y corregilas en **Catálogo…**, o agregá otros conectores con su forma, calado, brida, tornillos y fondo.
- En la vista 3D se ven la brida, el frente del conector y el cuerpo que entra en el case (el *fondo*). Dos conectores pueden ir pegados; la app avisa si las bridas se pisan o si un conector cae sobre el aluminio.

### Herrajes de Penn Elcom

El catálogo trae 61 artículos de Penn Elcom (cierres, manijas, esquineros, ruedas, platos, topes y ángulos) con su código. Para ver sólo los de una marca hay un selector en **Herrajes → Esquineros**, en la pestaña *Herrajes a mano* y en **Catálogo…**. Penn Elcom no publica todas las medidas: las que son estimadas quedan *sin verificar* y la nota de cada artículo dice cuáles. Medí la pieza antes de cortar, sobre todo el calado. La columna *Acabado* (zincado o negro) da el color con que se dibuja cada cierre, manija o esquinero.

Los cierres mariposa de dos mitades (L905/915 y parecidos) llevan el calado partido en la junta: una muesca abierta en la pared del cuerpo y otra en la de la tapa, y el perfil de cierre cortado a ese ancho en cada cierre. Sale así en los DXF, las placas, los planos, el instructivo, el 3D y el STEP. Lo define la medida *Calado en la tapa* del artículo en **Catálogo…**: los mm del alto del calado que quedan del lado de la tapa. Vacía, el calado va entero en el cuerpo, como en los demás cierres embutidos.

Los modelos 3D de 51 de esos artículos **vienen con la app**, ya asignados: al elegir el herraje se ve la pieza real en la vista 3D, los renders y el STEP del case. Faltan los del L908/915Z, H1080, C1385 y los ángulos, que se dibujan simplificados. Son propiedad de Penn Elcom y se incluyen con su autorización porque este es un proyecto no comercial (ver `flightcase/resources/modelos_3d/LEEME.txt`).

Para usar otro modelo, **Modelos 3D ▾ → Abrir la página del fabricante** lleva al de cada artículo, y **Modelos 3D ▾ → Cargar varios juntos, por código…** acepta los `.step` o los `.zip` como se bajan. Cada uno va al artículo que tiene su código en el nombre del archivo, y también al mismo herraje en otra terminación (zincado o negro). El que cargás vos reemplaza al que viene con la app.

### Modelos 3D de los herrajes (STEP)

![Conector BNC, jack y una pieza propia con su modelo STEP en el frente del case](captura-modelo-step.png)

Muchos fabricantes dan el modelo 3D de cada herraje en STEP (`.step` / `.stp`). En **Catálogo…**, elegí el artículo (un cierre, una manija, un conector, un accesorio propio…) y tocá **Modelos 3D ▾ → Cargar uno para el artículo elegido…**: la app copia el archivo a tu carpeta de datos (`modelos_3d/`) y lo deja en la columna *Modelo 3D*. Desde ahí, cada vez que el case use ese herraje, lo ponga la app (esquineros, cierres, manijas, bisagras, ruedas, platos, cazoletas y pies) o vos con **Herrajes a mano**:

- la **vista 3D** y los renders muestran la pieza real, con sus aristas, en vez de la caja simplificada;
- el **STEP del case** lleva el modelo del fabricante tal cual, con sus caras curvas (no en triángulos), ubicado y con su unidad (también si viene en pulgadas);
- un accesorio propio mide lo que mide su modelo (para las marcas, los avisos y los planos).
- un **logo** o un accesorio propio sale con los **colores de su modelo**, cara por cara, también en los planos y en el STEP del case. Los demás herrajes siguen con el color de su acabado; la columna *Color del modelo* lo cambia en cualquier artículo.

Al cargarlo, la app mira la forma de la pieza y propone cómo va puesta. *Frente del modelo* dice qué eje del modelo mira hacia afuera del case (vacío = `+Z`; si la pieza aparece de costado o al revés, probá con otro) y *Entra en la placa* cuántos milímetros quedan metidos en la madera (cierres embutidos, conectores); *Giro del modelo* lo gira de a 90° sobre la cara. En los esquineros la app busca la punta sola. El modelo de un cierre es la pieza entera, así que queda con el cuerpo cuando se abre la tapa. El STEP se lee sin librerías de CAD (planos, cilindros, conos, esferas, toros, superficies de revolución y de extrusión, B-splines y ensambles); los tests comparan los volúmenes con OpenCASCADE. Un herraje espejado va al STEP del case como superficies, porque un ensamble STEP no puede espejar una pieza.

Los tests comparan el resultado con OpenSCAD: los datos de 18 proyectos y variantes (`tests/golden/taller`) y las listas y DXF de 3 proyectos (`tests/golden/taller_paquete`). Para regenerarlos: `python tools/generar_golden.py ruta/a/flightcase-generador`.
