// Genera los valores esperados ejecutando el core.js REAL del simulador.
//
// Uso (desde la raíz del backend):
//   node tests/simulador/generar_valores.mjs ruta/a/core.js > tests/simulador/valores_core_js.json
//
// Vuelve a correrlo cada vez que cambie una regla de precios en el simulador: si el
// backend deja de coincidir, test_contra_simulador.py lo avisa.
//
// Los montos salen en céntimos enteros, redondeados como los muestra el simulador:
// Math.round(x * 100).

import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const ruta = process.argv[2];
if (!ruta) {
  console.error('Falta la ruta a core.js');
  process.exit(1);
}
const fuente = readFileSync(ruta, 'utf8');

// core.js está escrito para el navegador: se le da un window y un document mínimos.
const elemento = () => ({ innerHTML: '', className: '', textContent: '', appendChild() {}, remove() {} });
const vista = { render: () => '' };
const ventana = { Cliente: vista, Tecnico: vista, B2B: vista, Ops: vista };
const contexto = vm.createContext({
  window: ventana,
  document: { getElementById: elemento, createElement: elemento },
  setTimeout,
  clearTimeout,
  console,
});
vm.runInContext(fuente, contexto, { filename: 'core.js' });
const App = ventana.App;
App.boot(); // carga los datos de ejemplo; totalRequest los necesita

const c = (soles) => Math.round(soles * 100);
const NIVELES = ['Base', 'Pro', 'Elite'];
const MODOS = ['b2c', 'psi'];

function fila(neto, nivel, modo) {
  const q = App.quote(neto, nivel, modo);
  return [c(neto), nivel.toLowerCase(), modo, c(q.tarifa), c(q.fiscal), c(q.igv), c(q.total), c(q.detraccion)];
}

// --- cotizaciones con neto en soles enteros (lo normal: los técnicos ofertan sin céntimos)
const netosEnteros = [];
for (let n = 1; n <= 400; n++) netosEnteros.push(n);
for (let n = 425; n <= 3000; n += 25) netosEnteros.push(n);
netosEnteros.push(4999, 5000, 8000, 10000);
const cotizaciones = [];
for (const neto of netosEnteros) for (const nivel of NIVELES) for (const modo of MODOS) cotizaciones.push(fila(neto, nivel, modo));

// --- cotizaciones con céntimos en el neto
const netosConCentimos = [0.01, 0.5, 9.99, 33.33, 49.95, 66.67, 99.99, 105.93, 123.45, 250.5, 499.99, 699.99, 700.01, 999.99, 1234.56];
const cotizacionesConCentimos = [];
for (const neto of netosConCentimos) for (const nivel of NIVELES) for (const modo of MODOS) cotizacionesConCentimos.push(fila(neto, nivel, modo));

// --- total de una solicitud con ampliaciones (totalRequest)
const S = App.S();
const tecnicoDe = { base: 't_daniel', pro: 't_jorge', elite: 't_rosa' };
S.techs.find((t) => t.id === 't_rosa').nivel = 'Elite'; // en los datos de ejemplo no hay ningún Elite
const casosDeTotal = [
  { neto: 1000, ampliaciones: [['pendiente', 200]] },
  { neto: 1000, ampliaciones: [['aprobada', 200]] },
  { neto: 1000, ampliaciones: [['aprobada', 200], ['rechazada', 500], ['aprobada', 50]] },
  { neto: 90, ampliaciones: [] },
  { neto: 400, ampliaciones: [['aprobada', 150], ['pendiente', 80]] },
  { neto: 580, ampliaciones: [['aprobada', 45]] },
];
const totales = [];
for (const caso of casosDeTotal) {
  for (const nivel of Object.keys(tecnicoDe)) {
    for (const modo of MODOS) {
      const r = { techId: tecnicoDe[nivel], neto: caso.neto, modo, ampliaciones: caso.ampliaciones.map(([estado, neto]) => ({ estado, neto })) };
      const q = App.totalRequest(r);
      totales.push({
        neto: c(caso.neto),
        aprobadas: caso.ampliaciones.filter(([estado]) => estado === 'aprobada').map(([, neto]) => c(neto)),
        nivel,
        modo,
        ampliaciones_neto: c(q.ampNeto),
        total: c(q.total),
        tarifa: c(q.tarifa),
        igv: c(q.igv),
        fiscal: c(q.fiscal),
        base_total: c(q.base.total),
      });
    }
  }
}

// --- boletas partidas al tope de S/ 700
const montosDeBoleta = [0, 1, 100, 350.5, 699.99, 700, 700.01, 701, 1000, 1000.01, 1399.99, 1400, 1400.01, 1500, 2099.98, 2099.99, 2100, 2100.01, 2500, 2799.99, 2800, 3000, 3499.99, 4199.99, 5000];
for (let m = 650; m <= 3000; m += 50) montosDeBoleta.push(m);
const boletas = montosDeBoleta.map((m) => [c(m), App.partirBoletas(m).map(c)]);

// --- aporte por consumo del 1 %
const montosDeAporte = [0, 0.5, 1, 49.5, 50, 99.99, 100, 105.93, 150.5, 333.33, 699.99, 700, 700.01, 1000];
for (let m = 5; m <= 800; m += 5) montosDeAporte.push(m);
const aportes = montosDeAporte.map((m) => [c(m), c(App.aporteConsumo(m))]);

// --- cuota mensual del Nuevo RUS
const ventas = [0, 1, 2460, 4999.99, 5000, 5000.01, 6500, 7999.99, 8000, 8000.01, 20000];
const cuotas = ventas.map((v) => {
  const cuota = App.cuotaNrus(v);
  return [c(v), cuota === null ? null : c(cuota)];
});

const salida = {
  origen: 'core.js del simulador de CHAMBA, ejecutado con tests/simulador/generar_valores.mjs',
  sha256_de_core_js: createHash('sha256').update(fuente).digest('hex'),
  unidad: 'céntimos',
  columnas_de_cotizaciones: ['neto', 'nivel', 'modo', 'tarifa', 'fiscal', 'igv', 'total', 'detraccion'],
  cotizaciones,
  cotizaciones_con_centimos: cotizacionesConCentimos,
  totales_de_solicitud: totales,
  boletas,
  aportes,
  cuotas_nrus: cuotas,
};

// Una fila por línea: el archivo queda legible y los cambios se ven en el diff.
const filas = (lista) => '[\n' + lista.map((x) => '    ' + JSON.stringify(x)).join(',\n') + '\n  ]';
const partes = Object.entries(salida).map(([clave, valor]) => {
  const esTabla = Array.isArray(valor) && valor.length > 8;
  return `  ${JSON.stringify(clave)}: ${esTabla ? filas(valor) : JSON.stringify(valor)}`;
});
process.stdout.write('{\n' + partes.join(',\n') + '\n}\n');
