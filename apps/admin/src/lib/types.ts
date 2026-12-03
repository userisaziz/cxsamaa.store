/** Response shapes for the organization endpoints (mirror apps/api schemas). */
export interface Brand { id: string; name: string; description: string | null }
export interface Store { id: string; brand_id: string; name: string; location: string | null }
export interface Salesperson {
  id: string; store_id: string; name: string; email: string | null; role: string | null; shift: string | null; device_number: string | null;
}
export type UserRole = "SUPER_ADMIN" | "BRAND_ADMIN" | "STORE_MANAGER" | "SALESPERSON" | "OPERATOR";
export interface AppUser {
  id: string; email: string; full_name: string; role: UserRole; brand_id: string | null; store_id: string | null; salesperson_id: string | null; is_active: boolean;
}
export const ROLE_LABEL: Record<UserRole, string> = {
  SUPER_ADMIN: "Super admin", BRAND_ADMIN: "Brand admin", STORE_MANAGER: "Store manager", SALESPERSON: "Salesperson", OPERATOR: "Operations",
};
