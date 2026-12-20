// The access token lives only in memory (never localStorage or cookies readable by scripts).
let accessToken: string | null = null;
export const setAccessToken = (token: string | null) => { accessToken = token; };
export const getAccessToken = () => accessToken;
