// Tests for scripts/make-key.mjs:  node --test scripts/make-key.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';

import { mnemonicToEntropy as polkadotEntropy } from '@polkadot/util-crypto';
import { encodeAddress } from '@polkadot/keyring';
import { u8aToHex } from '@polkadot/util';

import {
  ALPHABET, KeyError, accountFromWords, backend, backendAvailable, formatKey, keyToWords,
  loginCheck, newKeyBytes, parseKey, signLikeWallet, verifyLikeWallet, wordsToBytes,
} from './make-key.mjs';

const SHAPE = /^WUDLANDS(-[0-9A-HJKMNP-TV-Z]{4}){7}$/;

// Substrate's dev phrase; its account is published in the Substrate docs (subkey inspect).
const DEV_WORDS = 'bottom drive obey lake curtain smoke basket hold race lonely fit walk';
const DEV_KEY = 'WUDLANDS-3946-MQXY-ADHS-K16B-CJR7-0XAZ-FC8F';
const DEV_PUBLIC_KEY = '0x46ebddef8cd9bb167dc30878d7113b7e168e6f0646beffd77d69d39bad76b47a';
const DEV_ADDRESS_42 = '5DfhGyQdFobKM8NsWvEeAKk5EQQgYe9AydgJ7rMB6E1EqRzV';

// Fixed vectors, so a port to the app (TypeScript) must give the same keys.
const FIXED = [
  [new Uint8Array(16), 'WUDLANDS-0000-0000-0000-0000-0000-0000-006X'],
  [new Uint8Array(16).fill(255), 'WUDLANDS-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZWBB'],
];

function samples(n) {
  return [...FIXED.map(([b]) => b), Uint8Array.from({ length: 16 }, (_, i) => i),
    ...Array.from({ length: n }, newKeyBytes)];
}

function refusal(text) {
  try {
    parseKey(text);
  } catch (e) {
    if (e instanceof KeyError) return e.code;
    throw e;
  }
  return null;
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

test('the dev phrase: key, words and account', async () => {
  const bytes = wordsToBytes(DEV_WORDS);
  assert.equal(formatKey(bytes), DEV_KEY);
  assert.equal(keyToWords(parseKey(DEV_KEY)), DEV_WORDS);
  const pair = await accountFromWords(keyToWords(parseKey(DEV_KEY)));
  assert.equal(u8aToHex(pair.publicKey), DEV_PUBLIC_KEY);
  assert.equal(encodeAddress(pair.publicKey, 42), DEV_ADDRESS_42);
  assert.ok(pair.address.startsWith('1')); // Polkadot format, as the app shows addresses
});

test('reading forgives case, prefix, separators and look-alikes', () => {
  // A key with both a 0 and a 1 in it, to try O/I/L.
  let key;
  do key = formatKey(newKeyBytes()); while (!/0/.test(key.slice(9)) || !/1/.test(key.slice(9)));
  const bytes = parseKey(key);
  const body = key.slice('WUDLANDS-'.length);
  for (const typed of [
    key.toLowerCase(),
    body,
    body.replace(/-/g, ''),
    body.replace(/-/g, ' '),
    `  wudlands ${body.replace(/-/g, '–')}  `,
    key.replace(/0/g, 'O').replace(/1/g, 'l'),
    key.replace(/0/g, 'o').replace(/1/g, 'I'),
  ]) {
    assert.deepEqual(parseKey(typed), bytes, typed);
  }
});

test('refuses U, a wrong length, stray characters and typos', () => {
  const k = DEV_KEY; // WUDLANDS-3946-MQXY-ADHS-K16B-CJR7-0XAZ-FC8F
  assert.equal(refusal(k.replace('MQXY', 'MQUY')), 'letter-u');
  assert.equal(refusal(k.slice(0, -1)), 'length');
  assert.equal(refusal(`${k}F`), 'length');
  assert.equal(refusal(k.replace('WUDLANDS', 'WUDLAND')), 'length');
  assert.equal(refusal(k.replace('FC8F', 'FC8#')), 'character');
  assert.equal(refusal(k.replace('3946', '3947')), 'check');
  assert.equal(refusal(k.replace('FC8F', 'FC8G')), 'check'); // a check character
  assert.equal(refusal(k.replace('3946-MQXY', 'MQXY-3946')), 'check'); // swapped groups
  // The 26th character carries 3 bits and 2 zero bits: F (01111) has the zero bits set.
  assert.equal(refusal(k.replace('-FC8F', '-FF8F')), 'padding');
  assert.equal(refusal(''), 'length');
});

test('every character a key may contain is in the alphabet once', () => {
  assert.equal(new Set(ALPHABET).size, 32);
  assert.doesNotMatch(ALPHABET, /[ILOU]/);
});

test('the login signature verifies (wallet form, checked in JS)', async () => {
  const pair = await accountFromWords(keyToWords(newKeyBytes()));
  const message = 'The Wudlands — Sign in with your wallet.\nNonce: 1';
  const signature = signLikeWallet(pair, message);
  assert.ok(verifyLikeWallet(pair.address, message, signature));
  assert.ok(!verifyLikeWallet(pair.address, `${message}2`, signature));
});

test('backend/auth.py accepts the login signature', { skip: !backendAvailable() && 'no backend Python' }, async () => {
  const pair = await accountFromWords(keyToWords(newKeyBytes()));
  for (const [label, ok, note] of loginCheck(pair)) assert.ok(ok, `${label} ${note}`);
  // And a signature from another key is refused.
  const other = await accountFromWords(keyToWords(newKeyBytes()));
  const { message } = backend('challenge', { address: pair.address });
  const verdict = backend('verify', { address: pair.address, message, signature: signLikeWallet(other, message) });
  assert.equal(verdict.signature[0], false);
});
