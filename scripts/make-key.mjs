#!/usr/bin/env node
// Wudlands key accounts on the command line: make a key, read one back, and check
// that the backend accepts its login signature.
//
//   node scripts/make-key.mjs               make a new key
//   node scripts/make-key.mjs <key>         read a key back
//   node --test scripts/make-key.test.mjs   round-trip tests
//
// The key format and the account live in app/lib/loginKey.mjs and
// app/lib/keyAccount.mjs, shared with the site; this is the command line around
// them. Keys made here are real accounts: don't send funds to them.
//
// The login check asks the backend itself: backend/routes/auth.py makes the
// challenge message, the pair signs it the way a wallet's signRaw does, and
// backend/auth.py checks it. It runs the project's Python (.venv/bin/python,
// or $PYTHON) and touches no database.

import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { u8aToHex } from '@polkadot/util';
import { KeyError, formatKey, keyToWords, newKeyBytes, parseKey } from '../app/lib/loginKey.mjs';
import { accountFromKey, signLogin, verifyLogin } from '../app/lib/keyAccount.mjs';

// --- The backend's own login code -------------------------------------------

const ROOT = fileURLToPath(new URL('..', import.meta.url));
export const PYTHON = process.env.PYTHON ?? path.join(ROOT, '.venv', 'bin', 'python');
const MARK = '@@make-key@@';
const BACKEND_PY = `
import asyncio, json, sys
d = json.load(sys.stdin)
if d["step"] == "challenge":
    from backend.routes.auth import ChallengeRequest, get_auth_challenge
    r = asyncio.run(get_auth_challenge(ChallengeRequest(address=d["address"])))
    out = {"message": r.message, "nonce": r.nonce}
else:
    from backend.auth import MessageValidator as M, SignatureVerifier as S
    a, m, s = d["address"], d["message"], d["signature"]
    pk = S._decode_address(a)
    out = {
        "publicKey": "0x" + pk.hex(),
        "format": M.validate_message_format(m, a),
        "expiry": M.validate_message_expiry(m),
        "signature": S.verify_signature(a, m, s),
        "wrapped": S._verify_raw_signature(pk, b"<Bytes>" + m.encode("utf-8") + b"</Bytes>", s),
        "changed": S.verify_signature(a, m.replace("Nonce: ", "Nonce: 0", 1), s),
    }
print("\\n${MARK}" + json.dumps(out))
`;

export function backendAvailable() {
  return existsSync(PYTHON);
}

// Runs one step in the backend's Python. The nonce check (validate_nonce_uniqueness)
// is left out on purpose: it writes to the database and has nothing to do with keys.
export function backend(step, data) {
  const env = { ...process.env };
  delete env.MONGODB_URI; // nothing here may reach a database
  const run = spawnSync(PYTHON, ['-c', BACKEND_PY], {
    cwd: ROOT,
    env,
    input: JSON.stringify({ step, ...data }),
    encoding: 'utf8',
    timeout: 60_000,
  });
  if (run.error) throw run.error;
  const line = run.stdout.split('\n').find((l) => l.startsWith(MARK));
  if (run.status !== 0 || !line) {
    throw new Error(`backend step "${step}" failed:\n${run.stderr || run.stdout}`);
  }
  return JSON.parse(line.slice(MARK.length));
}

// Signs a real challenge and has auth.py check it. Returns [label, ok, note] rows.
export function loginCheck(pair) {
  const rows = [];
  const challenge = backend('challenge', { address: pair.address });
  rows.push(['message from get_auth_challenge', true, `nonce ${challenge.nonce}`]);
  const signature = signLogin(pair, challenge.message);
  rows.push(['signed like a wallet (signRaw)', verifyLogin(pair.address, challenge.message, signature), '<Bytes>-wrapped, 64 bytes']);

  const v = backend('verify', { address: pair.address, message: challenge.message, signature });
  const publicKey = u8aToHex(pair.publicKey);
  rows.push(['auth.py reads the same public key', v.publicKey === publicKey, v.publicKey === publicKey ? '' : v.publicKey]);
  rows.push(['message format', v.format[0], v.format[1]]);
  rows.push(['message age', v.expiry[0], v.expiry[1]]);
  rows.push(['signature', v.signature[0], v.signature[1]]);
  rows.push(['signature is over <Bytes>...</Bytes>', v.wrapped, '']);
  rows.push(['changed message is refused', !v.changed[0], v.changed[0] ? 'accepted - wrong!' : '']);
  return rows;
}

// --- CLI ---------------------------------------------------------------------

async function main(args) {
  if (args.includes('-h') || args.includes('--help')) {
    console.log('Usage: node scripts/make-key.mjs [key]\n  no key: make a new one\n  a key:  read it back');
    return 0;
  }
  const input = args.join(' ').trim();
  let bytes;
  if (input) {
    try {
      bytes = parseKey(input);
    } catch (e) {
      if (!(e instanceof KeyError)) throw e;
      console.error(`Not a valid key: ${e.message}`);
      return 1;
    }
  } else {
    bytes = newKeyBytes();
  }

  const key = formatKey(bytes);
  const words = keyToWords(bytes);
  const pair = await accountFromKey(bytes);
  console.log(`Key         ${key}${input && input !== key ? '   (read from your input)' : ''}`);
  console.log(`Words       ${words}`);
  console.log(`Address     ${pair.address}`);
  console.log(`Public key  ${u8aToHex(pair.publicKey)}`);

  console.log('\nLogin check (backend/routes/auth.py makes the message, backend/auth.py checks it)');
  if (!backendAvailable()) {
    console.log(`  skipped: no Python at ${PYTHON} (set PYTHON=...)`);
    return 0;
  }
  const rows = loginCheck(pair);
  for (const [label, ok, note] of rows) {
    console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label.padEnd(38)}${note ? ` ${note}` : ''}`);
  }
  return rows.every(([, ok]) => ok) ? 0 : 1;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = await main(process.argv.slice(2));
}
