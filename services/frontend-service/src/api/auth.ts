import { request } from "./http";
import { extractTokens } from "./tokenStore";
import { normalizeUser, type Role, type SessionUser } from "./types";
import { decodeJwt } from "../lib/jwt";

const base = "/api/v1/auth";
const seg = (role: Role) => (role === "seller" ? "seller" : "buyer");

export interface RegisterBuyer {
  email: string;
  name: string;
  username: string;
  password: string;
  shipping_address: string;
}
export type RegisterSeller = Omit<RegisterBuyer, "shipping_address">;

export const authApi = {
  async createBuyerProfilePictureUpload(content_type: string, file_size: number) {
    return request<{ upload_url: string; object_key: string; content_type: string }>("auth", `${base}/buyer/profile-picture/upload-url`, {
      method: "POST",
      body: { content_type, file_size },
    });
  },
  async completeBuyerProfilePictureUpload(object_key: string, content_type: string, file_size: number) {
    return request<{ profile_picture_url?: string }>("auth", `${base}/buyer/profile-picture/complete`, {
      method: "POST",
      body: { object_key, content_type, file_size },
    });
  },
  async createSellerProfilePictureUpload(content_type: string, file_size: number) {
    return request<{ upload_url: string; object_key: string; content_type: string }>("auth", `${base}/seller/profile-picture/upload-url`, { method: "POST", body: { content_type, file_size } });
  },
  async completeSellerProfilePictureUpload(object_key: string, content_type: string, file_size: number) {
    return request("auth", `${base}/seller/profile-picture/complete`, { method: "POST", body: { object_key, content_type, file_size } });
  },
  async login(role: Role, username: string, password: string) {
    const data = await request("auth", `${base}/${seg(role)}/login`, {
      method: "POST",
      auth: false,
      body: { username, password },
    });
    return extractTokens(data);
  },

  registerBuyer: (body: RegisterBuyer) =>
    request("auth", `${base}/buyer/register`, { method: "POST", auth: false, body }),

  registerSeller: (body: RegisterSeller) =>
    request("auth", `${base}/seller/register`, { method: "POST", auth: false, body }),

  async me(role: Role, accessToken: string): Promise<SessionUser> {
    if (role === "admin") return normalizeUser(decodeJwt(accessToken));
    return normalizeUser(await request("auth", `${base}/${seg(role)}/me`));
  },


  updateBuyer: (patch: Partial<Pick<SessionUser, "name" | "email" | "username" | "shipping_address" | "phone_number" | "profile_picture_url">>) =>
    request("auth", `${base}/buyer/update`, { method: "PATCH", body: patch }),

  updateSeller: (patch: Partial<Pick<SessionUser, "name" | "email" | "phone_number">>) =>
    request("auth", `${base}/seller/update`, { method: "PATCH", body: patch }),

  requestVerification: (role: Role) =>
    request("auth", `${base}/${seg(role)}/verification/request`, { method: "POST" }),

  confirmVerification: (token: string) =>
    request("auth", `${base}/verify-email`, { query: { token }, auth: false }),

  saveGroqApiKey: (api_key: string) =>
    request("auth", `${base}/buyer/profile/llm-api-key`, { method: "PUT", body: { provider: "groq", api_key } }),

  groqApiKeyStatus: () => request<{ provider: string; configured: boolean }>("auth", `${base}/buyer/profile/llm-api-key`),

  deleteGroqApiKey: () =>
    request("auth", `${base}/buyer/profile/llm-api-key`, { method: "DELETE" }),

  changePassword: (role: Role, old_password: string, new_password: string) =>
    request("auth", `${base}/${seg(role)}/change-password`, {
      method: "POST",
      body: { old_password, new_password },
    }),

  deleteBuyer: (username: string, password: string) =>
    request("auth", `${base}/buyer/delete`, { method: "DELETE", body: { username, password } }),

  adminUserCount: () => request("auth", `${base}/admin/users/count`),
  adminCustomerStats: (period: string) =>
    request("auth", `${base}/admin/customers/statistics`, { query: { period } }),
};
