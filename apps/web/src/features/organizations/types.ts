import { z } from "zod";

export const ROLES = ["owner", "admin", "member", "viewer"] as const;
export const roleSchema = z.enum(ROLES);
export type Role = z.infer<typeof roleSchema>;

export const ROLE_LABELS: Record<Role, string> = {
  owner: "Owner",
  admin: "Admin",
  member: "Member",
  viewer: "Viewer",
};

export type Permission =
  | "tenant:update"
  | "members:view"
  | "members:manage"
  | "documents:upload"
  | "documents:manage"
  | "workflows:request"
  | "workflows:view_all"
  | "workflows:approve"
  | "workflows:configure"
  | "workflows:set_approvers"
  | "usage:view";

export const organizationSchema = z.object({
  id: z.uuid(),
  name: z.string(),
  slug: z.string(),
  role: roleSchema,
  permissions: z.array(z.string()),
  manageable_roles: z.array(roleSchema),
});
export type Organization = z.infer<typeof organizationSchema>;

/** Only decides what to show. The API checks every request itself. */
export function may(organization: Organization, permission: Permission): boolean {
  return organization.permissions.includes(permission);
}
