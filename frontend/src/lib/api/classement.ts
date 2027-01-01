/** Catégories, règles de classement et tags. Une fonction par route ; `query` (« ?a=1&b=2 ») est ajouté tel quel à l'URL. */
import { api } from "@/lib/api"
import type { ApiBody, ApiResponse, Id } from "./types"

/** GET /categories */
export const getCategories = <T = ApiResponse<"/categories", "get">>(query = "") => api.get<T>(`/categories${query}`)

/** POST /categories */
export const postCategories = <T = ApiResponse<"/categories", "post">>(body?: ApiBody<"/categories", "post">) => api.post<T>(`/categories`, body)

/** DELETE /categories/:id */
export const deleteCategoriesById = <T = void>(id: Id) => api.delete<T>(`/categories/${id}`)

/** PATCH /categories/:id */
export const patchCategoriesById = <T = ApiResponse<"/categories/{category_id}", "patch">>(id: Id, body: ApiBody<"/categories/{category_id}", "patch">) => api.patch<T>(`/categories/${id}`, body)

/** GET /category-groups */
export const getCategoryGroups = <T = ApiResponse<"/category-groups", "get">>() => api.get<T>(`/category-groups`)

/** POST /category-groups */
export const postCategoryGroups = <T = ApiResponse<"/category-groups", "post">>(body?: ApiBody<"/category-groups", "post">) => api.post<T>(`/category-groups`, body)

/** PATCH /category-groups/:id */
export const patchCategoryGroupsById = <T = ApiResponse<"/category-groups/{group_id}", "patch">>(id: Id, body: ApiBody<"/category-groups/{group_id}", "patch">) => api.patch<T>(`/category-groups/${id}`, body)

/** DELETE /category-groups/:id */
export const deleteCategoryGroupsById = <T = void>(id: Id) => api.delete<T>(`/category-groups/${id}`)

/** POST /categorization-rules/ */
export const postCategorizationRules = <T = ApiResponse<"/categorization-rules/", "post">>(body?: ApiBody<"/categorization-rules/", "post">) => api.post<T>(`/categorization-rules/`, body)

/** GET /tags */
export const getTags = <T = ApiResponse<"/tags", "get">>() => api.get<T>(`/tags`)

/** GET /categorization-rules/ */
export const getCategorizationRules = <T = ApiResponse<"/categorization-rules/", "get">>() => api.get<T>(`/categorization-rules/`)

/** DELETE /categorization-rules/:id */
export const deleteCategorizationRulesById = <T = void>(id: Id) => api.delete<T>(`/categorization-rules/${id}`)

/** PATCH /categorization-rules/:id */
export const patchCategorizationRulesById = <T = ApiResponse<"/categorization-rules/{rule_id}", "patch">>(id: Id, body: ApiBody<"/categorization-rules/{rule_id}", "patch">) => api.patch<T>(`/categorization-rules/${id}`, body)

/** POST /categorization-rules/:id/apply */
export const postCategorizationRulesByIdApply = <T = ApiResponse<"/categorization-rules/{rule_id}/apply", "post">>(id: Id) => api.post<T>(`/categorization-rules/${id}/apply`)

/** POST /categorization-rules/apply-all */
export const postCategorizationRulesApplyAll = <T = ApiResponse<"/categorization-rules/apply-all", "post">>(body?: unknown) => api.post<T>(`/categorization-rules/apply-all`, body)

/** POST /tags */
export const postTags = <T = ApiResponse<"/tags", "post">>(body?: ApiBody<"/tags", "post">) => api.post<T>(`/tags`, body)

/** PATCH /tags/:id */
export const patchTagsById = <T = ApiResponse<"/tags/{tag_id}", "patch">>(id: Id, body?: ApiBody<"/tags/{tag_id}", "patch">) => api.patch<T>(`/tags/${id}`, body)

/** DELETE /tags/:id */
export const deleteTagsById = <T = void>(id: Id) => api.delete<T>(`/tags/${id}`)

/** GET /transfer-rules */
export const getTransferRules = <T = ApiResponse<"/transfer-rules", "get">>() => api.get<T>(`/transfer-rules`)

/** POST /transfer-rules */
export const postTransferRules = <T = ApiResponse<"/transfer-rules", "post">>(body?: ApiBody<"/transfer-rules", "post">) => api.post<T>(`/transfer-rules`, body)

/** PATCH /transfer-rules/:id */
export const patchTransferRulesById = <T = ApiResponse<"/transfer-rules/{rule_id}", "patch">>(id: Id, body?: ApiBody<"/transfer-rules/{rule_id}", "patch">) => api.patch<T>(`/transfer-rules/${id}`, body)

/** DELETE /transfer-rules/:id */
export const deleteTransferRulesById = <T = void>(id: Id) => api.delete<T>(`/transfer-rules/${id}`)

/** POST /transfer-rules/apply */
export const postTransferRulesApply = <T = ApiResponse<"/transfer-rules/apply", "post">>(query = "", body?: unknown) => api.post<T>(`/transfer-rules/apply${query}`, body)
