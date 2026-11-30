import { api } from "./client";

// matches backend app/schemas/auth.py (camelCase JSON)
export interface AuthUser {
  id: number;
  email: string;
  name: string;
  initials: string;
}

interface TokenResponse {
  accessToken: string;
  tokenType: string;
  user: AuthUser;
}

export const MIN_PASSWORD = 8; // RegisterIn.password min_length

export async function login(email: string, password: string): Promise<TokenResponse> {
  return (await api.post<TokenResponse>("/auth/login", { email, password })).data;
}

export async function register(displayName: string, email: string, password: string): Promise<TokenResponse> {
  return (await api.post<TokenResponse>("/auth/register", { displayName, email, password })).data;
}

export async function me(): Promise<AuthUser> {
  return (await api.get<AuthUser>("/auth/me")).data;
}
