import type { components } from "./schema";
import { apiRequest } from "./client";

export type Friend = components["schemas"]["Friend"];
export type PublicUser = components["schemas"]["PublicUser"];

export function getFriends(): Promise<Friend[]> {
  return apiRequest<Friend[]>("/friends");
}

export function addFriend(userId: number): Promise<PublicUser> {
  return apiRequest<PublicUser>(`/friends/${userId}`, { method: "POST" });
}

export function removeFriend(userId: number): Promise<void> {
  return apiRequest<void>(`/friends/${userId}`, { method: "DELETE" });
}

export function searchUsers(text: string): Promise<PublicUser[]> {
  return apiRequest<PublicUser[]>(`/users?search=${encodeURIComponent(text)}`);
}
