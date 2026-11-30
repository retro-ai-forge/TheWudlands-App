// Webpack loader for @scure/sr25519 (used by @polkadot/util-crypto, so by the
// key login). The library writes the label "proving", a zero byte, "0" as
// `proving${'\0'}0`. Next's minifier folds that into the template literal as
// `proving\00`, an octal escape that no browser accepts in a template: the
// whole chunk fails to load and a key can't sign in (seen live 2026-11-30).
// The same text as a plain string, which the minifier leaves as it is.
// scripts/next-build/check-chunks.mjs fails the build if anything like it slips
// through again.

const FOLDED = "`proving${'\\0'}0`";
const PLAIN = "'proving\\x000'";

module.exports = function sr25519NullByte(source) {
  return source.split(FOLDED).join(PLAIN);
};
