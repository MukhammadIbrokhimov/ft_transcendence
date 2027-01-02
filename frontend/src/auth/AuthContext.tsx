import { AuthContext } from "./authContextValue";

import { startNotifications, stopNotifications } from "../api/notifications";

import { useCallback, useEffect, useState, type ReactNode } from "react";

import {
  getCurrentUser,
  login as loginRequest,
  logout as logoutRequest,
  signup as signupRequest,
  type LoginData,
  type SignupData,
  type User,
} from "../api/auth";

type AuthProviderProps = {
  children: ReactNode;
};

export function AuthProvider({ children }: AuthProviderProps) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [hasAuthError, setHasAuthError] = useState(false);
  const [isLoggingIn, setIsLoggingIn] = useState(false);
  const [isSigningUp, setIsSigningUp] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  const loadCurrentUser = useCallback(async () => {
    try {
      setUser(await getCurrentUser());
      setHasAuthError(false);
    } catch {
      setHasAuthError(true);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(loadCurrentUser);
  }, [loadCurrentUser]);

  // One notification socket for the whole app, open while someone is logged in.
  const userId = user?.id;
  useEffect(() => {
    if (userId === undefined) {
      return;
    }
    startNotifications();
    return stopNotifications;
  }, [userId]);

  const retryAuth = useCallback(() => {
    setIsLoading(true);
    setHasAuthError(false);
    return loadCurrentUser();
  }, [loadCurrentUser]);

  async function login(data: LoginData) {
    setIsLoggingIn(true);

    try {
      const authenticatedUser = await loginRequest(data);
      setUser(authenticatedUser);
      setHasAuthError(false);
    } finally {
      setIsLoggingIn(false);
    }
  }

  async function signup(data: SignupData) {
    setIsSigningUp(true);

    try {
      const authenticatedUser = await signupRequest(data);
      setUser(authenticatedUser);
      setHasAuthError(false);
    } finally {
      setIsSigningUp(false);
    }
  }

  async function logout() {
    setIsLoggingOut(true);

    try {
      await logoutRequest();
    } finally {
      setUser(null);
      setIsLoggingOut(false);
    }
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        hasAuthError,
        isLoggingIn,
        isSigningUp,
        isLoggingOut,
        retryAuth,
        login,
        signup,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
