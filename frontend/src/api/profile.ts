import type { components } from "./schema";
import { ApiError, ensureCsrfToken } from "./client";

export type ProfileUpdate = {
  display_name?: string;
  avatar?: File;
};

export type ProfileUpdateProgress = (progress: number) => void;

type User = components["schemas"]["User"];

export function updateProfile(
  data: ProfileUpdate,
  onProgress?: ProfileUpdateProgress,
): Promise<User> {
  return new Promise((resolve, reject) => {
    void ensureCsrfToken()
      .then((csrfToken) => {
        const formData = new FormData();

        if (data.display_name !== undefined) {
          formData.append("display_name", data.display_name);
        }

        if (data.avatar) {
          formData.append("avatar", data.avatar);
        }

        const xhr = new XMLHttpRequest();

        xhr.open("PATCH", "/api/users/me");
        xhr.withCredentials = true;
        xhr.setRequestHeader("X-CSRFToken", csrfToken);

        xhr.upload.addEventListener("progress", (event) => {
          if (event.lengthComputable && onProgress) {
            onProgress(Math.round((event.loaded / event.total) * 100));
          }
        });

        xhr.addEventListener("load", () => {
          let response: unknown;

          try {
            response = xhr.responseText ? JSON.parse(xhr.responseText) : null;
          } catch {
            reject(new Error("Invalid response from the server."));
            return;
          }

          if (xhr.status >= 200 && xhr.status < 300) {
            if (response === null) {
              reject(new Error("The profile response was empty."));
              return;
            }

            resolve(response as User);
          } else {
            reject(new ApiError(xhr.status, response));
          }
        });

        xhr.addEventListener("error", () => {
          reject(new Error("Profile update request failed."));
        });

        xhr.send(formData);
      })
      .catch(reject);
  });
}
