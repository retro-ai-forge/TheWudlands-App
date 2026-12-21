/**
 * The story editor remembers whose stories it showed last (localStorage, written by
 * twinejs-integrated/src/util/story-owners.ts), so a login that ran out hides nothing.
 * A real Log out forgets it: without a login the editor then shows only stories
 * written without one, and an editor open in any tab loads again. The stories stay in
 * the browser and come back with their account.
 */
const EDITOR_ACCOUNT_KEY = "wudlands-editor-account";

export function forgetEditorAccount(): void {
  try {
    localStorage.removeItem(EDITOR_ACCOUNT_KEY);
  } catch {
    // Storage unreachable: nothing is remembered there either.
  }
}
