import { apiRequest } from "./client";

export type User = {
  id: number;
  username: string;
  email: string;
  display_name: string;
  avatar: string | null;
};

export type SignupData = {
  username: string;
  email: string;
  password: string;
  display_name: string;
};

export type LoginData = {
  email: string;
  password: string;
};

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
