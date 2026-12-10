import { EASY_PEASY, type TutorialText } from "./easyPeasy";
import { STORYTELLER } from "./storyteller";

// Every quest's words by tutorial id, one file per set.
export const QUEST_TEXTS: Record<string, TutorialText> = { ...EASY_PEASY, ...STORYTELLER };
