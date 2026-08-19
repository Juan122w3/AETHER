# AETHER-TV1 — Vehículo de prueba de dos capas apiladas en serie

**Especificación de un vehículo de prueba en silicio para validar las
predicciones eléctricas y térmicas del estudio de arquitectura AETHER.**

Juan Pablo Bellini — Infinity Industries, Córdoba, Argentina

---

## 1. Propósito

Esto es un **instrumento de medición, no un producto**. No tiene función de
cómputo, ni interfaz de memoria, ni materiales exóticos. Su único propósito es
confirmar o refutar cinco predicciones específicas de un modelo cuyos
parámetros hoy no están validados.

Todo elemento que no sirve a una medición fue removido. El diseño usa
únicamente procesos en producción comercial: un nodo CMOS maduro, vías de
cobre (TSV) y bonding híbrido oblea a oblea.

**Afirmación falsable bajo prueba:** en un apilamiento conectado en serie, la
realimentación electrotérmica diferencial es negativa — una capa más caliente
disipa *menos* potencia que sus vecinas. El modelo predice dP/dT ≈ −2,8 W/K en
serie contra +7,3 W/K en paralelo. Si la medición muestra que el signo en
serie es positivo, el resultado central del estudio es incorrecto.

---

## 2. Predicciones bajo prueba

| # | Predicción | Magnitud medida | Se refuta si |
|---|---|---|---|
| P1 | El apilamiento en serie reduce la corriente a la mitad a potencia constante | Corriente de alimentación, 2 capas en serie vs una sola | La reducción difiere de 2× en más de 5 % |
| P2 | La sobretensión de una capa ociosa satura por debajo de la ruptura | Tensión del nodo intermedio vs actividad | La tensión diverge o supera V_total − 0,2 V |
| P3 | El desbalance agota la ventana en nanosegundos | Transitorio del nodo tras un escalón de actividad | El establecimiento supera ampliamente 100 ns, o no hay excursión |
| P4 | **La serie invierte la realimentación térmica diferencial** | Potencia por capa vs temperatura por capa | La capa caliente consume *más* potencia |
| P5 | El arranque requiere secuenciado de precarga | Tensión del nodo durante el encendido sin precarga | La tensión se reparte uniformemente sin asistencia |

P4 es la razón de existir del vehículo. P1 a P3 son mediciones de apoyo que
además sirven para calibrar los parámetros del modelo.

---

## 3. Arquitectura

Dos dados de silicio, apilados cara a cara por bonding híbrido, conectados
**eléctricamente en serie**: el riel de alimentación de la capa inferior es la
tierra de la capa superior.

```
            ┌─────────────────────────────┐
   V_total  │  CAPA 2   carga + sensores  │   dominio 0,75 – 1,50 V
            ├─────────────────────────────┤
   V_mid    │   bonding híbrido + TSV     │   ← nodo flotante, la medición
            ├─────────────────────────────┤
            │  CAPA 1   carga + sensores  │   dominio 0 – 0,75 V
   GND      │           + toda la E/S     │
            └─────────────────────────────┘
                 sustrato del encapsulado
```

**V_mid es todo el experimento.** Como las dos capas conducen la misma
corriente *I*, y v₁ = V_mid mientras que v₂ = V_total − V_mid, medir V_mid e
*I* entrega directamente las dos tensiones y las dos potencias:

```
P₁ = V_mid · I          P₂ = (V_total − V_mid) · I
```

No hace falta sensar corriente por capa. Una sola medición de tensión entrega
la distribución de potencia completa.

### 3.1 Parámetros del dado

| Parámetro | Valor | Justificación |
|---|---|---|
| Nodo de proceso | 65 nm o 28 nm, CMOS bulk | La validación de física no requiere nodo avanzado; los maduros son mucho más económicos en MPW |
| Área por capa | 25 mm² (5 × 5 mm) | Suficiente para un gradiente térmico medible, chico para precio de lanzadera |
| Tensión nominal por capa | 0,75 V | Coincide con el modelo |
| Tensión del apilamiento | 1,50 V | Dos capas en serie |
| Corriente objetivo | 13,3 A a 20 W | Define el dimensionado del arreglo de carga |
| Densidad de potencia | 80 W/cm² | **Alcanza un disipador pasivo** |
| Bonding | Híbrido Cu–Cu, cara a cara | En producción (Sony, AMD, Intel) |
| Conexión entre capas | Vías de cobre (TSV) | Estándar |

Se prefiere el nodo de 65 nm para un primer vehículo: allí la fuga se ubica
entre 5 % y 15 % de la corriente activa, que es el rango que el modelo asume,
y el acceso a MPW es económico.

---

## 4. Generadores de carga

Cada capa lleva un arreglo de celdas de carga digitales cuyo factor de
actividad se fija por configuración, no por carga de trabajo. Esto convierte
al desbalance en una **variable independiente** en lugar de algo a inferir.

**Celda:** un oscilador de anillo pequeño con compuerta de habilitación, o un
registro de desplazamiento con reloj manejando una carga capacitiva fija.
Ambos producen una corriente de conmutación proporcional a la actividad.

**Bancos:** 128 bancos habilitables de forma independiente por capa. La
resolución de actividad es 1/128 ≈ 0,78 %, más fina que cualquier desbalance
que el modelo considere significativo.

**Dimensionado:** cada capa debe absorber los 13,3 A completos a actividad
máxima, es decir unos 0,53 A/mm². El arreglo también debe alcanzar actividad
*baja* sin detenerse, ya que P2 requiere llevar una capa hacia cero.

**Direccionamiento espacial:** los bancos se distribuyen en grilla sobre el
dado para poder concentrar actividad en una región. Esto crea un punto
caliente controlable en el plano, separado del gradiente entre capas.

---

## 5. Sensores

### 5.1 Tensión del nodo intermedio — la medición principal

Dos caminos independientes, porque P2 y P3 tienen requisitos incompatibles.

| Camino | Propósito | Requisito |
|---|---|---|
| **Camino DC** | P2, tensión de equilibrio | ADC integrado, ≥ 10 bits, LSB ≤ 1 mV, referido a la tierra de la capa 1 |
| **Camino transitorio** | P3, dinámica de nanosegundos | Buffer seguidor de fuente hacia un pad analógico dedicado; osciloscopio externo ≥ 1 GHz |

El buffer debe presentar alta impedancia de entrada: el nodo es flotante y su
desacople es de apenas decenas de nanofaradios a este tamaño de dado, de modo
que una corriente de carga de unos pocos miliamperios perturba lo que se
intenta medir.

### 5.2 Temperatura

**Cuatro diodos térmicos por capa**, ubicados en el centro y en tres esquinas.
Dispositivos PNP de sustrato o diodos conectados como tales, con fuente de
corriente externa y lectura por ΔV_BE. Resolución objetivo 0,5 K, exactitud
absoluta 2 K tras calibración.

La ubicación importa: P4 requiere una diferencia de temperatura *entre capas*,
de modo que al menos un diodo de cada capa debe estar alineado verticalmente
con su contraparte.

### 5.3 Calefactores dedicados

Resistores de polisilicio o metal, excitados de forma independiente y
distribuidos sobre cada capa. Desacoplan la excitación térmica de la
eléctrica: sin ellos, calentar una capa implica necesariamente cambiar su
actividad, y P4 se vuelve inmedible porque dos variables se mueven juntas.

**Este es el elemento de diseño más importante para P4.** Los calefactores
deben poder elevar una capa 20 K respecto de la otra manteniendo ambas capas
a actividad idéntica.

### 5.4 Corriente de alimentación

Se mide externamente con un shunt de precisión en el camino de alimentación
del apilamiento. Como la corriente es común a ambas capas, una sola medición
alcanza.

---

## 6. Arranque y protección

Con el apilamiento sin energizar, aplicar 1,50 V sobre dos capas inactivas
reparte la tensión por relación de impedancias, no de forma uniforme. La capa
de mayor impedancia puede quedarse con casi toda.

**Precarga de derivación:** una llave integrada que fija V_mid en 0,75 V desde
una fuente auxiliar durante el encendido, y se libera una vez que ambas capas
están activas. La llave debe poder deshabilitarse por configuración, porque P5
requiere observar qué ocurre *sin* ella.

**Recorte por sobretensión:** un comparador más un dispositivo de derivación
que actúa si las excursiones de V_mid superan un umbral programable. El modelo
ubica la respuesta requerida en unos 600 ns para un apilamiento completo; a
esta escala el desacople es de 50 nF y la corriente de 13,3 A, de modo que el
margen es comparable. Un comparador integrado convencional es adecuado — este
no es un problema de sub-nanosegundos.

---

## 7. Acceso de prueba

Toda la entrada/salida digital está en la **capa 1**, que está referida a
tierra. La capa 2 opera sobre un riel flotante, de modo que su configuración
y lectura cruzan el límite de dominio por una de dos vías:

- **desplazadores de nivel** sobre el escalón de 0,75 V, o
- **acoplamiento capacitivo en alterna**, que no transporta nivel de continua y
  es el enfoque que el estudio de arquitectura asume para la comunicación
  entre capas.

Incluir ambos, seleccionables, sería en sí mismo un resultado secundario útil:
el estudio asume que el acoplamiento capacitivo es adecuado y nunca lo
verificó.

Una cadena de scan configura los bancos de carga, los calefactores y los
umbrales de recorte. Los pads analógicos llevan el camino transitorio de
tensión y las conexiones de los diodos térmicos.

---

## 8. Plan de medición

### M1 — Escalamiento de corriente (valida P1)

Mantener la potencia total en 10 W. Medir la corriente de alimentación con
(a) sólo la capa 1 activa y alimentada externamente a 0,75 V, y (b) ambas
capas en serie a 1,50 V.

*Esperado:* la corriente en serie es la mitad. *Confianza:* alta; es
Kirchhoff. Su valor es de calibración, no de descubrimiento.

### M2 — Equilibrio bajo desbalance (valida P2)

Mantener la capa 1 al 100 % de actividad. Barrer la capa 2 desde 100 % hasta
0 %. En cada punto, esperar al régimen permanente térmico y eléctrico, y
registrar V_mid.

*Predicción del modelo:* V_mid sube a medida que la capa 2 se desocupa, y
**satura** en lugar de diverger, porque la fuga de la capa 2 crece
exponencialmente hasta conducir la corriente común. El valor de saturación
calibra los parámetros de fuga sobre los que se apoya todo el estudio.

*Se refuta si:* V_mid diverge hacia V_total, o la saturación ocurre a una
tensión que implica parámetros de fuga muy alejados de los supuestos.

### M3 — Respuesta transitoria (valida P3)

Desde operación balanceada, aplicar un escalón controlado a la actividad de la
capa 2. Capturar V_mid por el camino transitorio.

*Predicción del modelo:* con 10 % de desbalance y 50 nF de capacidad de nodo
con 13,3 A de corriente, el nodo recorre 50 mV en aproximadamente 1,9 ns, y
luego se establece cuando la realimentación por fuga toma el control.

Barrer el tamaño del escalón entre 5 % y 50 % y construir la curva de tiempo
de deriva. Esto pone a prueba directamente la afirmación de que el balanceo no
puede ser regulatorio.

### M4 — Signo de la realimentación térmica (valida P4) — **el experimento central**

Mantener **ambas capas a actividad idéntica**. Usar los calefactores de la
capa 2 para elevar su temperatura en escalones de hasta 20 K por encima de la
capa 1. En cada escalón, registrar V_mid, la corriente de alimentación y las
temperaturas de ambas capas. Calcular P₁ y P₂.

*Predicción del modelo:* a medida que la capa 2 se calienta, su fuga aumenta,
por lo que requiere **menos tensión** para conducir la corriente común. V_mid
por lo tanto **baja**, y la potencia de la capa 2 **disminuye**. dP₂/dT₂ es
negativo.

*Control:* repetir con las capas alimentadas en **paralelo** — ambas a 0,75 V
desde fuentes separadas, usando los mismos calefactores y la misma actividad.
Aquí la fuga de la capa caliente se suma directamente a su propia corriente,
de modo que su potencia debería **aumentar**.

**La comparación entre las dos configuraciones, sobre el mismo silicio, con
los mismos calefactores, es el resultado.** Una diferencia de signo entre
ambas no se explica por error de calibración.

*Se refuta si:* la configuración en serie muestra dP/dT ≥ 0, o si las dos
configuraciones no difieren.

### M5 — Arranque (valida P5)

Encender con la precarga deshabilitada, capturando V_mid. Repetir con la
precarga habilitada.

*Predicción del modelo:* sin precarga la tensión se reparte por relación de
impedancias y una capa queda momentáneamente sobreexigida. Con precarga se
establece de forma limpia.

### M6 — Inyección de falla (destructiva, al final)

Forzar una capa a circuito abierto mediante una llave de configuración.
Capturar la respuesta del recorte y la excursión de V_mid. Ejecutar al final,
ya que puede dañar el dispositivo.

---

## 9. Lo que este vehículo omite deliberadamente

| Omitido | Por qué |
|---|---|
| Canal de MoS₂ | No agrega efecto medible a esta escala; no existe PDK |
| Interfaz óptica | Valida ancho de banda, que no es lo que está bajo prueba |
| Microcanales bifásicos | 80 W/cm² se resuelve con disipador pasivo |
| Vías de nanotubos | Los TSV de cobre son eléctricamente equivalentes aquí |
| Contactos semimetálicos | La resistencia de contacto no afecta la física del apilamiento |
| Más de dos capas | La física es idéntica; dos capas dan un nodo flotante |
| Cualquier función de cómputo | Los generadores de carga son más controlables que una carga real |

Cada omisión elimina un modo de falla que podría confundir la medición. Si el
vehículo falla, la causa debería ser inequívoca.

---

## 10. Qué debe aportar la planta de fabricación

Para pasar de esta especificación a una cotización:

1. **Kit de diseño de proceso (PDK)** para el nodo elegido, incluyendo modelos
   de diodo térmico y de dispositivos analógicos.
2. **Reglas de diseño de bonding híbrido**: paso mínimo de pad, tolerancia de
   alineamiento, dimensiones de TSV y zonas de exclusión.
3. **Confirmación** de si dos dados del mismo diseño pueden unirse cara a cara
   con el superior invertido, o si se requieren dos juegos de máscaras
   distintos.
4. **Cronograma y precio de MPW** para el nodo, y si se ofrecen apilamientos
   unidos en corridas de lanzadera o requieren lote dedicado.
5. **Opciones de encapsulado** compatibles con disipador pasivo y acceso a
   pads analógicos.

La pregunta crítica para una primera conversación es el punto 3: si las dos
capas pueden compartir un juego de máscaras. Si pueden, el costo baja
sustancialmente. Si no, el vehículo necesita dos diseños y el presupuesto
aproximadamente se duplica.

---

## 11. Estado de este documento

Esto es una especificación, no un diseño. No existe GDS, no existe netlist, y
ninguno de los circuitos de sensado fue diseñado. Establece qué debe
construirse y qué debe medirse, con el detalle suficiente para que un socio de
fabricación pueda decir si el trabajo corresponde a lo que hace.

El modelo que este vehículo pondría a prueba es público y reproducible. Sus
parámetros son estimaciones declaradas; precisamente por eso hace falta medir.
