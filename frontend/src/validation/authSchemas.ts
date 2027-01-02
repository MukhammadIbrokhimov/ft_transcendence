import { z } from "zod";

// loginSchema
export const loginSchema = z.object({
  email: z.string().email("validation.invalidEmail").max(254, "validation.emailMaxLength"),
  password: z
    .string()
    .min(1, "validation.passwordRequired")
    .max(128, "validation.passwordMaxLength"),
});

// signupSchema
export const signupSchema = z
  .object({
    display_name: z
      .string()
      .trim()
      .min(1, "validation.displayNameRequired")
      .max(150, "validation.displayNameMaxLength"),
    username: z
      .string()
      .trim()
      .min(1, "validation.usernameRequired")
      .max(150, "validation.usernameMaxLength")
      .regex(/^[\p{L}\p{N}_@.+-]+$/u, "validation.usernameInvalid"),
    email: z.string().trim().email("validation.invalidEmail").max(254, "validation.emailMaxLength"),
    password: z
      .string()
      .min(8, "validation.passwordMinLength")
      .max(128, "validation.passwordMaxLength")
      .refine((password) => !/^\d+$/.test(password), {
        message: "validation.passwordNumeric",
      }),
    confirmPassword: z
      .string()
      .min(8, "validation.confirmPasswordMinLength")
      .max(128, "validation.confirmPasswordMaxLength"),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "validation.passwordMismatch",
    path: ["confirmPassword"],
  });

// profileSchema
export const profileSchema = z.object({
  display_name: z
    .string()
    .trim()
    .min(1, "validation.displayNameRequired")
    .max(150, "validation.displayNameMaxLength"),
});

export type LoginFormData = z.infer<typeof loginSchema>;
export type SignupFormData = z.infer<typeof signupSchema>;
export type ProfileFormData = z.infer<typeof profileSchema>;
