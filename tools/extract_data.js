// Usage: node extract_data.js page.html  -> prints {"CHAR":{...},"BOOKS":[...]} as JSON
const fs = require('fs'), vm = require('vm');
const s = fs.readFileSync(process.argv[2], 'utf8');
const at = (m) => { const i = s.indexOf(m); if (i < 0) throw new Error('marker not found: ' + m); return i; };
const iEye = at('var EYE'), iLangs = at('var LANGS'), iBooks = at('var BOOKS = ['), iById = at('var BY_ID');
const code = s.slice(iEye, iLangs) + '\n' + s.slice(iBooks, iById) + '\n;({CHAR: CHAR, BOOKS: BOOKS})';
process.stdout.write(JSON.stringify(vm.runInNewContext(code, {})));
