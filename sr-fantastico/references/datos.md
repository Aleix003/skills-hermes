# Los datos de la plantilla

La plantilla `assets/mesa-de-trabajo.html` pinta tres pantallas (la mesa, Entender y el banco de ideas) a partir de un solo bloque JSON, `<script id="datos" type="application/json">`. Solo se cambia ese bloque. La plantilla trae como ejemplo la mesa de su especialización y el mapa de su negocio digital, hechos a mano el 18 dic 2026: míralos antes de rellenar.

Cada pantalla sale solo si su clave está: una mesa sin mapa lleva `mesa` y no `tema`. Todo el texto es texto plano (la plantilla no interpreta HTML). Dentro del JSON, escribe `<\/` en lugar de `</`.

## Arriba

| Campo | Qué lleva |
| --- | --- |
| `titulo` | «Mesa de trabajo: …» o «Mapa del tema: …» |
| `fecha` | La de hoy, «18 dic 2026» |
| `de_donde` | Una o dos frases: qué has leído entero y qué solo por el título. Si lo leíste todo, se puede omitir |

## `mesa`

| Campo | Qué lleva |
| --- | --- |
| `pide` | Lo que dijo él, entre comillas: «mesa de trabajo: mi especialización» |
| `pregunta` | La pregunta, en una frase |
| `modo` | `pensar`, `decidir`, `planificar` o `producir`. El quinto, entender, es la pantalla `tema` |
| `raiz` | Opcional: el texto corto del centro del esquema; si falta, sale la pregunta |
| `fuentes` | Lista de `{n, t}`: una cifra y de dónde sale («59», «tarjetas de tu proyecto definir idea») |
| `fijado` | Parte 1. Lista de `{titulo, texto, barras?, duda?, notas}`. `barras`: `[{t:"Mercado", v:47}]` en %. `duda`: si es viejo, la pregunta de si sigue igual |
| `bloques_titulo` | El título de la parte 2: «Tus tres opciones…», «Los temas…», «Los pasos…», «El guion…» |
| `bloques` | Parte 2. Lista de `{etiqueta, titulo, pro?, contra?, puntuar?, notas}`. `etiqueta`: «Opción A», «Paso 1», «Punto 1». `puntuar`: solo en decidir, los nombres de sus criterios; si son métricas propuestas por la mesa, dilo en lo fijado. Opcionales: `prioridad` y `tiempo` (en planificar, «alta», «3 h»), y `pasos`, una lista con el paso a paso de cómo hacerlo (en producir) |
| `choques` | Parte 3. Lista: una frase suelta (un hueco) o `{que, notas}`, una contradicción con todas las notas que chocan, cada una con su `fecha` y su `origen` |
| `piensa` | Parte 4. Lista de preguntas |
| `cierre` | Parte 5. Lista de `{t, d}`: qué y adónde va |

El esquema se arma solo: una rama con las notas de lo fijado, una por bloque, y las de choques y preguntas.

## Una nota

`{t, fecha?, origen?, nueva?, texto?, donde?}`

- `t`: el título tal cual.
- `origen`: `tuya`, `ia` o `pegado`.
- `nueva`: `true` si entró después del último mapa o de la última mesa de esa pregunta.
- `texto`: el texto de la nota, entero si cabe; si es muy larga, lo que importa para la pregunta, con sus frases literales entre comillas.
- `donde`: si no hay texto, dónde está («Heptabase, en proyecto-definir-idea»).

## `tema`

| Campo | Qué lleva |
| --- | --- |
| `pide`, `titulo` | Como en la mesa |
| `vistazo` | Lista de `{n, t}`: tres cifras como mucho |
| `tramos` | Lista de `{titulo, sub, paradas}` |
| `paradas` | Lista de `{n, t, f, a, c}`: `n`, «Paso 1»; `t`, su nombre; `f`, la idea en una frase; `a`, las notas de lo aprendido; `c`, las de su caso |
| `fundamentos` | Lista de `{t, f, notas}`, sin tope: el fundamento, su frase y las notas de las que sale. Sale arriba |
| `choques` | Como en la mesa: todas las contradicciones del tema |
| `experto` | Hasta 5 `{t, porque}`: conceptos o pasos que un experto echaría en falta. La página los marca «de fuera, no de tus notas» |
| `abierto` | Opcional: la decisión abierta de ese tema |
| `observaciones` | Lo que el mapa enseña sin leer nada: dónde su caso está vacío, notas sin título… |

Cada nota de `a` y `c` puede ser un título suelto, `[título, aviso]` (por ejemplo `["Ventaja injusta", "ejercicio por hacer"]`) o una nota entera como arriba.

## `banco`

`{filas: [{idea, de, estado, entro}]}`. `de`: la etiqueta de su proyecto o área. `estado`: `nueva`, `en incubación`, `elegida`, `descartada` o `aparcada`; vacío es nueva.
