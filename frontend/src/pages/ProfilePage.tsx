import { useEffect, useState } from "react";
import type { ChangeEvent } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useTranslation } from "react-i18next";
import { ApiError } from "../api/client";
import { updateProfile } from "../api/profile";
import FormField from "../components/forms/FormField";
import { useAuth } from "../auth/useAuth";
import { profileSchema } from "../validation/authSchemas";
import type { ProfileFormData } from "../validation/authSchemas";

const MAX_AVATAR_SIZE = 2 * 1024 * 1024;
const ALLOWED_AVATAR_TYPES = ["image/png", "image/jpeg", "image/webp"];

const ProfilePage = () => {
  const { t, i18n } = useTranslation();
  const { user, updateUser } = useAuth();

  const [avatarFile, setAvatarFile] = useState<File | null>(null);
  const [avatarPreview, setAvatarPreview] = useState<string | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [successMessage, setSuccessMessage] = useState("");

  const {
    register,
    handleSubmit,
    reset,
    setError,
    clearErrors,
    formState: { errors, isDirty },
  } = useForm<ProfileFormData>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      display_name: user?.display_name ?? "",
    },
  });

  useEffect(() => {
    reset({ display_name: user?.display_name ?? "" });
  }, [user, reset]);

  useEffect(() => {
    if (!avatarPreview) return;

    return () => {
      URL.revokeObjectURL(avatarPreview);
    };
  }, [avatarPreview]);

  const clearAvatarPreview = () => {
    setAvatarPreview(null);
  };

  const handleAvatarChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];

    setSuccessMessage("");
    clearErrors("root.server");
    clearAvatarPreview();

    if (!file) {
      setAvatarFile(null);
      return;
    }

    if (!ALLOWED_AVATAR_TYPES.includes(file.type)) {
      setAvatarFile(null);
      event.target.value = "";
      setError("root.server", {
        type: "manual",
        message: "pages.profile.invalidImage",
      });
      return;
    }

    if (file.size > MAX_AVATAR_SIZE) {
      setAvatarFile(null);
      event.target.value = "";
      setError("root.server", {
        type: "manual",
        message: "pages.profile.imageTooLarge",
      });
      return;
    }

    setAvatarPreview(URL.createObjectURL(file));
    setAvatarFile(file);
    setUploadProgress(null);
  };

  const onSubmit = async (data: ProfileFormData) => {
    if (!avatarFile && !isDirty) return;

    setIsSaving(true);
    setSuccessMessage("");
    setUploadProgress(avatarFile ? 0 : null);
    clearErrors("root.server");

    try {
      const updatedUser = await updateProfile(
        {
          display_name: data.display_name,
          ...(avatarFile ? { avatar: avatarFile } : {}),
        },
        avatarFile ? setUploadProgress : undefined,
      );

      updateUser(updatedUser);
      reset({ display_name: updatedUser.display_name });
      setAvatarFile(null);
      clearAvatarPreview();
      setUploadProgress(null);
      setSuccessMessage("pages.profile.success");
    } catch (error) {
      if (error instanceof ApiError && error.data) {
        const backendErrors = error.data as Record<string, unknown>;

        Object.entries(backendErrors).forEach(([field, value]) => {
          const messages = Array.isArray(value)
            ? value.filter((message): message is string => typeof message === "string")
            : typeof value === "string"
              ? [value]
              : [];

          const message = messages.length ? messages.join("\n") : "validation.profileUpdate";

          if (field === "display_name") {
            setError("display_name", {
              type: "server",
              message,
            });
          } else {
            setError("root.server", {
              type: "server",
              message,
            });
          }
        });
      } else {
        setError("root.server", {
          type: "server",
          message: "validation.profileUpdate",
        });
      }
    } finally {
      setIsSaving(false);
    }
  };

  const rootServerMessage = errors.root?.server?.message;
  const displayedAvatar = avatarPreview || user?.avatar;

  if (!user) return null;

  return (
    <div className="min-h-screen bg-background px-4 py-10 text-text">
      <section className="mx-auto w-full max-w-lg rounded-lg bg-surface p-6 shadow-md">
        <h1 className="mb-6 text-2xl font-bold">{t("pages.profile.title")}</h1>

        <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-5">
          <fieldset disabled={isSaving} className="space-y-5">
            <div className="flex flex-col items-center gap-3">
              {displayedAvatar ? (
                <img
                  src={displayedAvatar}
                  alt={t("pages.profile.avatar")}
                  className="h-28 w-28 rounded-full border border-border object-cover"
                />
              ) : (
                <div
                  className="flex h-28 w-28 items-center justify-center rounded-full border border-border bg-background text-2xl font-semibold"
                  aria-label={t("pages.profile.avatar")}
                >
                  {user.username.charAt(0).toUpperCase()}
                </div>
              )}

              <label
                htmlFor="avatar"
                className="cursor-pointer rounded-md border border-border px-4 py-2 text-sm font-medium hover:bg-background peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-primary"
              >
                {t("pages.profile.chooseAvatar")}
              </label>

              <input
                id="avatar"
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={handleAvatarChange}
                className="peer sr-only"
              />
            </div>

            <div>
              <label className="mb-1 block text-sm font-medium text-text-muted">
                {t("pages.profile.username")}
              </label>
              <p className="rounded-md border border-border bg-background p-2">{user.username}</p>
            </div>

            <div>
              <label className="mb-1 block text-sm font-medium text-text-muted">
                {t("pages.profile.email")}
              </label>
              <p className="rounded-md border border-border bg-background p-2">{user.email}</p>
            </div>

            <FormField<ProfileFormData>
              name="display_name"
              label={t("pages.profile.displayName")}
              register={register}
              error={errors.display_name?.message}
            />
          </fieldset>

          {uploadProgress !== null && (
            <div className="space-y-1">
              <div className="flex justify-between text-sm text-text-muted">
                <span>{t("pages.profile.uploadProgress")}</span>
                <span>{uploadProgress}%</span>
              </div>
              <progress
                aria-label={t("pages.profile.uploadProgress")}
                className="h-2 w-full accent-primary"
                value={uploadProgress}
                max="100"
              />
            </div>
          )}

          {rootServerMessage && (
            <p role="alert" className="text-sm text-red-500">
              {i18n.exists(rootServerMessage) ? t(rootServerMessage) : rootServerMessage}
            </p>
          )}

          {successMessage && (
            <p role="status" className="text-sm text-green-600">
              {t(successMessage)}
            </p>
          )}

          <button
            type="submit"
            disabled={isSaving || (!avatarFile && !isDirty)}
            className="w-full rounded-md bg-primary px-4 py-2 text-background hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isSaving
              ? avatarFile
                ? t("pages.profile.uploading")
                : t("pages.profile.saving")
              : t("pages.profile.save")}
          </button>
        </form>
      </section>
    </div>
  );
};

export default ProfilePage;
