import { createContext } from "react";
import type { LoginData, SignupData, User } from "../api/auth";

export type AuthContextValue = {
  user: User | null;
  isLoading: boolean;
  hasAuthError: boolean;
  isLoggingIn: boolean;
  isSigningUp: boolean;
  isLoggingOut: boolean;
  retryAuth: () => Promise<void>;
  login: (data: LoginData) => Promise<void>;
  signup: (data: SignupData) => Promise<void>;
  logout: () => Promise<void>;
  updateUser: (user: User) => void;
};

export const AuthContext = createContext<AuthContextValue | undefined>(undefined);
