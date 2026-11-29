#!/usr/bin/env node
// Wudlands key accounts - a test script, not used by the app yet.
//
//   node scripts/make-key.mjs               make a new key
//   node scripts/make-key.mjs <key>         read a key back
//   node --test scripts/make-key.test.mjs   round-trip tests
//
// A key is 16 random bytes, written as WUDLANDS- and 7 groups of 4:
//   - the bytes as 26 Crockford base32 characters (128 bits padded with two
//     zero bits at the end to 130),
//   - then 2 check characters: the first 10 bits of SHA-256(bytes).
// The same 16 bytes are the entropy of a 12-word BIP39 phrase, and the phrase
// is a Polkadot account (sr25519, no derivation path) - the same account a
// wallet makes when it imports those words. So the key IS the account's
// secret: keys made here are real accounts, don't send funds to them.
//
// The login check asks the backend itself: backend/auth_routes.py makes the
// challenge message, the pair signs it the way a wallet's signRaw does, and
// backend/auth.py checks it. It runs the project's Python (.venv/bin/python,
// or $PYTHON) and touches no database.

import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { entropyToMnemonic, mnemonicToEntropy } from '@scure/bip39';
import { wordlist } from '@scure/bip39/wordlists/english';
import { Keyring } from '@polkadot/keyring';
import { cryptoWaitReady, signatureVerify } from '@polkadot/util-crypto';
import { stringToU8a, u8aToHex, u8aWrapBytes } from '@polkadot/util';

export const ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';
export const PREFIX = 'WUDLANDS';
export const KEY_BYTES = 16;
const BODY_CHARS = 26; // ceil(128 / 5)
const KEY_CHARS = BODY_CHARS + 2; // + 2 check characters = 7 groups of 4
const GROUP = 4;
const VALUES = new Map([...ALPHABET].map((ch, i) => [ch, i]));
// Whitespace and every dash a keyboard or a word processor might put in.
const SEPARATORS = /[\s\-‐-―−]/g;

export class KeyError extends Error {
  constructor(code, message) {
    super(message);
    this.name = 'KeyError';
    this.code = code; // 'length' | 'letter-u' | 'character' | 'padding' | 'check'
  }
}

export function newKeyBytes() {
  return crypto.getRandomValues(new Uint8Array(KEY_BYTES));
}

function toBase32(bytes) {
  let acc = 0;
  let bits = 0;
  let out = '';
  for (const byte of bytes) {
    acc = (acc << 8) | byte;
    bits += 8;
    while (bits >= 5) {
      bits -= 5;
      out += ALPHABET[(acc >> bits) & 31];
    }
    acc &= (1 << bits) - 1;
  }
  if (bits > 0) out += ALPHABET[(acc << (5 - bits)) & 31]; // zero bits at the end
  return out;
}

// Returns the bytes and the bits left over after the last whole byte.
function fromBase32(text) {
  const bytes = [];
  let acc = 0;
  let bits = 0;
  for (const ch of text) {
    acc = (acc << 5) | VALUES.get(ch);
    bits += 5;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((acc >> bits) & 255);
    }
    acc &= (1 << bits) - 1;
  }
  return { bytes: Uint8Array.from(bytes), rest: acc };
}

function checkChars(bytes) {
  const hash = createHash('sha256').update(bytes).digest();
  const ten = (hash[0] << 2) | (hash[1] >> 6); // the first 10 bits
  return ALPHABET[ten >> 5] + ALPHABET[ten & 31];
}

export function formatKey(bytes) {
  if (!(bytes instanceof Uint8Array) || bytes.length !== KEY_BYTES) {
    throw new TypeError(`a key holds exactly ${KEY_BYTES} bytes`);
  }
  const chars = toBase32(bytes) + checkChars(bytes);
  return [PREFIX, ...chars.match(/.{4}/g)].join('-');
}

function place(i) {
  return `group ${Math.floor(i / GROUP) + 1}, character ${(i % GROUP) + 1}`;
}

// Reads a key the way a person may type it back: any case, with or without
// WUDLANDS and the dashes, O for 0, I or L for 1. Returns the 16 bytes or
// throws a KeyError with a message meant for the player.
export function parseKey(text) {
  let s = String(text).normalize('NFKC').toUpperCase().replace(SEPARATORS, '');
  // Drop the prefix before mapping letters: WUDLANDS has an L (and a U).
  if (s.startsWith(PREFIX)) s = s.slice(PREFIX.length);
  s = s.replace(/O/g, '0').replace(/[IL]/g, '1');

  if (s.length !== KEY_CHARS) {
    const hint = s.startsWith('WUD') ? ' Check the word WUDLANDS at the start.' : '';
    throw new KeyError(
      'length',
      `A key is WUDLANDS and 7 groups of 4 characters (28). This one has ${s.length}.${hint}`,
    );
  }
  for (let i = 0; i < s.length; i++) {
    if (VALUES.has(s[i])) continue;
    if (s[i] === 'U') {
      throw new KeyError('letter-u', `There is a U in ${place(i)}. Keys never use U - is it a V?`);
    }
    throw new KeyError('character', `"${s[i]}" in ${place(i)} is not a key character (digits and letters only).`);
  }

  const { bytes, rest } = fromBase32(s.slice(0, BODY_CHARS));
  if (rest !== 0) {
    const allowed = [...ALPHABET].filter((_, v) => (v & 3) === 0).join(', ');
    throw new KeyError('padding', `The key is mistyped in ${place(BODY_CHARS - 1)}: there it can only be ${allowed}.`);
  }
  if (checkChars(bytes) !== s.slice(BODY_CHARS)) {
    throw new KeyError('check', 'This key has a typo somewhere - compare it with what you wrote down.');
  }
  return bytes;
}

export function keyToWords(bytes) {
  return entropyToMnemonic(bytes, wordlist);
}

export function wordsToBytes(words) {
  return mnemonicToEntropy(words.trim().toLowerCase().split(/\s+/).join(' '), wordlist);
}

export async function accountFromWords(words) {
  await cryptoWaitReady();
  return new Keyring({ type: 'sr25519', ss58Format: 0 }).addFromMnemonic(words);
}

// What a wallet's signRaw({ type: 'bytes' }) does: sign <Bytes>message</Bytes>.
export function signLikeWallet(pair, message) {
  return u8aToHex(pair.sign(u8aWrapBytes(stringToU8a(message))));
}

export function verifyLikeWallet(address, message, signature) {
  return signatureVerify(u8aWrapBytes(stringToU8a(message)), signature, address).isValid;
}

// --- The backend's own login code -------------------------------------------

const ROOT = fileURLToPath(new URL('..', import.meta.url));
export const PYTHON = process.env.PYTHON ?? path.join(ROOT, '.venv', 'bin', 'python');
const MARK = '@@make-key@@';
const BACKEND_PY = `
import asyncio, json, sys
d = json.load(sys.stdin)
if d["step"] == "challenge":
    from backend.auth_routes import ChallengeRequest, get_auth_challenge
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
  const signature = signLikeWallet(pair, challenge.message);
  rows.push(['signed like a wallet (signRaw)', verifyLikeWallet(pair.address, challenge.message, signature), '<Bytes>-wrapped, 64 bytes']);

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
  const pair = await accountFromWords(words);
  console.log(`Key         ${key}${input && input !== key ? '   (read from your input)' : ''}`);
  console.log(`Words       ${words}`);
  console.log(`Address     ${pair.address}`);
  console.log(`Public key  ${u8aToHex(pair.publicKey)}`);

  console.log('\nLogin check (backend/auth_routes.py makes the message, backend/auth.py checks it)');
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
