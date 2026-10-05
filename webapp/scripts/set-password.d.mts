export function generatePassword(words?: number): string;
export function hashPassword(password: string, salt?: string): string;
export function upsertEnvLine(text: string, key: string, value: string): string;
export function refuseIfTooLong(password: string): string | null;
