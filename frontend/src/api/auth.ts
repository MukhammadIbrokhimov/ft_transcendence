import type { components } from "./schema";
import { apiRequest } from "./client";

export type User = components["schemas"]["User"];
export type SignupData = components["schemas"]["SignupRequest"];
export type LoginData = components["schemas"]["LoginRequest"];

export function signup(data: SignupData): Promise<User> {
  return apiRequest<User>("/auth/signup", {
    method: "POST",
    body: data,
  });
}

export function login(data: LoginData): Promise<User> {
  return apiRequest<User>("/auth/login", {
    method: "POST",
    body: data,
  });
}

export function logout(): Promise<void> {
  return apiRequest<void>("/auth/logout", {
    method: "POST",
  });
}

export async function getCurrentUser(): Promise<User | null> {
  const user = await apiRequest<User | null | undefined>("/auth/me");

  if (user === undefined) {
    return null;
  }

  if (user === null) {
    throw new Error("The current-user response was empty.");
  }

  return user;
}
