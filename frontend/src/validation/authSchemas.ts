import { z } from "zod";

// loginSchema
export const loginSchema = z.object({
  email: z.string().email("Invalid email address"),
  password: z.string().min(1, "Password is required").max(128),
});

// signupSchema
export const signupSchema = z
  .object({
    username: z
      .string()
      .trim()
      .min(1, "Username is required")
      .max(150)
      .regex(/^[\p{L}\p{N}_@.+-]+$/u, "Invalid username"),
    email: z.string().trim().email("Invalid email address").max(254),
    password: z
      .string()
      .min(8, "Password must be at least 8 characters")
      .max(128, "Password must be at most 128 characters"),
    confirmPassword: z.string().min(8).max(128),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords don't match",
    path: ["confirmPassword"],
  });

export type LoginFormData = z.infer<typeof loginSchema>;
export type SignupFormData = z.infer<typeof signupSchema>;
