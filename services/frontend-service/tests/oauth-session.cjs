const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../src/context/AuthContext.tsx'), 'utf8');
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;

async function check(pathname, abortProfile) {
  const effects = [];
  let session = { access: null, refresh: null, role: null };
  let requests = 0;
  const exports = {};
  const react = {
    createContext: () => ({ Provider: () => null }),
    useState: initial => [typeof initial === 'function' ? initial() : initial, () => {}],
    useCallback: callback => callback,
    useMemo: factory => factory(),
    useEffect: effect => effects.push(effect),
  };
  vm.runInNewContext(compiled, {
    exports,
    window: { location: { pathname }, addEventListener() {}, removeEventListener() {} },
    require(name) {
      if (name === 'react') return react;
      if (name === 'react/jsx-runtime') return { jsx: () => null };
      if (name.endsWith('/tokenStore')) return { tokenStore: {
        get: () => session,
        clear: () => { session = { access: null }; },
      } };
      if (name.endsWith('/auth')) return { authApi: { me: async () => {
        requests++;
        if (abortProfile) throw new Error('Navigation aborted request');
        return { name: 'Test Buyer' };
      } } };
      if (name.endsWith('/jwt')) return {};
      throw new Error(`Unexpected import: ${name}`);
    },
  });
  exports.AuthProvider({ children: null });
  // Child callback effect saves tokens before the parent's mount effect runs.
  session = { access: 'test-access', refresh: 'test-refresh', role: 'buyer' };
  effects.forEach(effect => effect());
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(session.access, 'test-access');
  assert.equal(requests, pathname === '/auth/google/callback' ? 0 : 1);
}

(async () => {
  await check('/auth/google/callback', true);
  await check('/shop', false);
  console.log('PASS: OAuth callback preserves tokens during navigation; shop loads the profile.');
})().catch(error => { console.error(error); process.exitCode = 1; });
