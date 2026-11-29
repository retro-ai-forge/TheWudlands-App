// Tests for the login keys (app/lib/loginKey.mjs, app/lib/keyAccount.mjs) and
// scripts/make-key.mjs:  node --test scripts/make-key.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';

import { mnemonicToEntropy as polkadotEntropy } from '@polkadot/util-crypto';
import { encodeAddress } from '@polkadot/keyring';
import { u8aToHex } from '@polkadot/util';

import {
  ALPHABET, KeyError, formatKey, keyToWords, newKeyBytes, parseKey, wordsToBytes,
} from '../app/lib/loginKey.mjs';
import { accountFromKey, signLogin, verifyLogin } from '../app/lib/keyAccount.mjs';
import { backend, backendAvailable, loginCheck } from './make-key.mjs';

const SHAPE = /^WUDLANDS(-[0-9A-HJKMNP-TV-Z]{4}){7}$/;

// Substrate's dev phrase; its account is published in the Substrate docs (subkey inspect).
const DEV_WORDS = 'bottom drive obey lake curtain smoke basket hold race lonely fit walk';
const DEV_KEY = 'WUDLANDS-3946-MQXY-ADHS-K16B-CJR7-0XAZ-FCXG';
const DEV_PUBLIC_KEY = '0x46ebddef8cd9bb167dc30878d7113b7e168e6f0646beffd77d69d39bad76b47a';
const DEV_ADDRESS_42 = '5DfhGyQdFobKM8NsWvEeAKk5EQQgYe9AydgJ7rMB6E1EqRzV';

// Fixed vectors: any other implementation of the format must give the same keys.
const FIXED = [
  [new Uint8Array(16), 'WUDLANDS-0000-0000-0000-0000-0000-0000-0000'],
  [new Uint8Array(16).fill(255), 'WUDLANDS-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZWBH'],
  [Uint8Array.from({ length: 16 }, (_, i) => i), 'WUDLANDS-000G-40R4-0M30-E209-185G-R38E-1WEC'],
];

function samples(n) {
  return [...FIXED.map(([b]) => b), ...Array.from({ length: n }, newKeyBytes)];
}

function refusal(text) {
  try {
    parseKey(text);
  } catch (e) {
    if (e instanceof KeyError) return e;
    throw e;
  }
  return null;
}

const body = (key) => key.slice('WUDLANDS-'.length).replace(/-/g, '');

// A second GF(32) (x^5 + x^2 + 1), by shift-and-add instead of tables, to check the
// codewords independently of the encoder: every key must vanish at alpha and alpha^2.
function gfMul(a, b) {
  let p = 0;
  for (; b; b >>= 1) {
    if (b & 1) p ^= a;
    a <<= 1;
    if (a & 32) a ^= 0b100101;
  }
  return p;
}
function evaluate(symbols, x) {
  return symbols.reduce((v, s) => gfMul(v, x) ^ s, 0);
}

test('key -> bytes -> key', () => {
  for (const bytes of samples(500)) {
    const key = formatKey(bytes);
    assert.match(key, SHAPE);
    assert.deepEqual(parseKey(key), bytes);
    assert.equal(formatKey(parseKey(key)), key);
  }
});

test('words -> entropy -> the same bytes', () => {
  for (const bytes of samples(200)) {
    const words = keyToWords(bytes);
    assert.equal(words.split(' ').length, 12);
    assert.deepEqual(wordsToBytes(words), bytes);
    // The keyring reads the words with its own BIP39 code - it must see the same entropy.
    assert.deepEqual(polkadotEntropy(words), bytes);
  }
});

test('fixed keys', () => {
  for (const [bytes, key] of FIXED) assert.equal(formatKey(bytes), key);
});

test('every key is a Reed-Solomon codeword (checked by separate arithmetic)', () => {
  for (const bytes of samples(300)) {
    const symbols = [...body(formatKey(bytes))].map((ch) => ALPHABET.indexOf(ch));
    assert.equal(evaluate(symbols, 2), 0); // alpha
    assert.equal(evaluate(symbols, 4), 0); // alpha^2
  }
});

test('every one-character typo is caught and placed in its group', () => {
  for (const bytes of samples(40)) {
    const b = body(formatKey(bytes));
    for (let i = 0; i < b.length; i++) {
      for (const ch of ALPHABET) {
        if (ch === b[i]) continue;
        const e = refusal(b.slice(0, i) + ch + b.slice(i + 1));
        assert.ok(e, `typo at ${i} passed`);
        assert.equal(e.code, 'typo');
        assert.equal(e.group, Math.floor(i / 4) + 1);
        assert.match(e.message, new RegExp(`group ${Math.floor(i / 4) + 1}\\b`));
      }
    }
  }
});

test('every two neighbours swapped and every two typos are caught', () => {
  for (const bytes of samples(10)) {
    const b = [...body(formatKey(bytes))];
    for (let i = 0; i < b.length - 1; i++) {
      if (b[i] === b[i + 1]) continue;
      const s = [...b];
      [s[i], s[i + 1]] = [s[i + 1], s[i]];
      assert.ok(refusal(s.join('')), `swap at ${i} passed`);
    }
    // Every pair of positions, with a few different wrong characters at each.
    for (let i = 0; i < b.length; i++) {
      for (let j = i + 1; j < b.length; j++) {
        for (const shift of [1, 7, 19, 31]) {
          const s = [...b];
          s[i] = ALPHABET[(ALPHABET.indexOf(s[i]) + shift) % 32];
          s[j] = ALPHABET[(ALPHABET.indexOf(s[j]) + ((shift * 5) % 31) + 1) % 32];
          assert.ok(refusal(s.join('')), `typos at ${i} and ${j} passed`);
        }
      }
    }
  }
});

test('the dev phrase: key, words and account', async () => {
  const bytes = wordsToBytes(DEV_WORDS);
  assert.equal(formatKey(bytes), DEV_KEY);
  assert.equal(keyToWords(parseKey(DEV_KEY)), DEV_WORDS);
  const pair = await accountFromKey(parseKey(DEV_KEY));
  assert.equal(u8aToHex(pair.publicKey), DEV_PUBLIC_KEY);
  assert.equal(encodeAddress(pair.publicKey, 42), DEV_ADDRESS_42);
  assert.ok(pair.address.startsWith('1')); // Polkadot format, as the app shows addresses
});

test('reading forgives case, the word, separators and look-alikes', () => {
  // A key with both a 0 and a 1 in it, to try O/I/L.
  let key;
  do key = formatKey(newKeyBytes()); while (!/0/.test(body(key)) || !/1/.test(body(key)));
  const bytes = parseKey(key);
  const tail = key.slice('WUDLANDS-'.length);
  for (const typed of [
    key.toLowerCase(),
    tail,
    tail.replace(/-/g, ''),
    tail.replace(/-/g, ' '),
    `  wudlands ${tail.replace(/-/g, '–')}  `,
    key.replace(/0/g, 'O').replace(/1/g, 'l'),
    key.replace(/0/g, 'o').replace(/1/g, 'I'),
  ]) {
    assert.deepEqual(parseKey(typed), bytes, typed);
  }
});

test('refuses U, a wrong length and stray characters, naming the group', () => {
  const k = DEV_KEY; // WUDLANDS-3946-MQXY-ADHS-K16B-CJR7-0XAZ-FCXG
  assert.deepEqual([refusal(k.replace('MQXY', 'MQUY')).code, refusal(k.replace('MQXY', 'MQUY')).group], ['letter-u', 2]);
  assert.equal(refusal(k.slice(0, -1)).code, 'length');
  assert.equal(refusal(`${k}G`).code, 'length');
  assert.match(refusal(k.replace('WUDLANDS', 'WUDLAND')).message, /WUDLANDS at the start/);
  assert.deepEqual([refusal(k.replace('FCXG', 'FCX#')).code, refusal(k.replace('FCXG', 'FCX#')).group], ['character', 7]);
  assert.equal(refusal('').code, 'length');
});

test('the alphabet has 32 characters, none of I L O U', () => {
  assert.equal(new Set(ALPHABET).size, 32);
  assert.doesNotMatch(ALPHABET, /[ILOU]/);
});

test('the login signature verifies (wallet form, checked in JS)', async () => {
  const pair = await accountFromKey(newKeyBytes());
  const message = 'The Wudlands — Sign in with your wallet.\nNonce: 1';
  const signature = signLogin(pair, message);
  assert.ok(verifyLogin(pair.address, message, signature));
  assert.ok(!verifyLogin(pair.address, `${message}2`, signature));
});

test('backend/auth.py accepts the login signature', { skip: !backendAvailable() && 'no backend Python' }, async () => {
  const pair = await accountFromKey(newKeyBytes());
  for (const [label, ok, note] of loginCheck(pair)) assert.ok(ok, `${label} ${note}`);
  // And a signature from another key is refused.
  const other = await accountFromKey(newKeyBytes());
  const { message } = backend('challenge', { address: pair.address });
  const verdict = backend('verify', { address: pair.address, message, signature: signLogin(other, message) });
  assert.equal(verdict.signature[0], false);
});
