import * as classement from "@/lib/api/classement"
import { BODY, describeApiCases } from "@/test/support/apiCases"

describeApiCases("classement", classement, [
  { fn: "getCategories", args: ["?include_archived=true"], method: "GET", path: "/categories", query: "?include_archived=true" },
  { fn: "postCategories", args: [BODY], method: "POST", path: "/categories", body: BODY },
  { fn: "deleteCategoriesById", args: [7], method: "DELETE", path: "/categories/7" },
  { fn: "patchCategoriesById", args: [7, BODY], method: "PATCH", path: "/categories/7", body: BODY },
  { fn: "getCategoryGroups", method: "GET", path: "/category-groups" },
  { fn: "postCategoryGroups", args: [BODY], method: "POST", path: "/category-groups", body: BODY },
  { fn: "patchCategoryGroupsById", args: [7, BODY], method: "PATCH", path: "/category-groups/7", body: BODY },
  { fn: "deleteCategoryGroupsById", args: [7], method: "DELETE", path: "/category-groups/7" },
  { fn: "postCategorizationRules", args: [BODY], method: "POST", path: "/categorization-rules/", body: BODY },
  { fn: "getTags", method: "GET", path: "/tags" },
  { fn: "getCategorizationRules", method: "GET", path: "/categorization-rules/" },
  { fn: "deleteCategorizationRulesById", args: [7], method: "DELETE", path: "/categorization-rules/7" },
  { fn: "patchCategorizationRulesById", args: [7, BODY], method: "PATCH", path: "/categorization-rules/7", body: BODY },
  { fn: "postCategorizationRulesByIdApply", args: [7], method: "POST", path: "/categorization-rules/7/apply" },
  { fn: "postCategorizationRulesApplyAll", args: [BODY], method: "POST", path: "/categorization-rules/apply-all", body: BODY },
  { fn: "postTags", args: [BODY], method: "POST", path: "/tags", body: BODY },
  { fn: "patchTagsById", args: [7, BODY], method: "PATCH", path: "/tags/7", body: BODY },
  { fn: "deleteTagsById", args: [7], method: "DELETE", path: "/tags/7" },
  { fn: "getTransferRules", method: "GET", path: "/transfer-rules" },
  { fn: "postTransferRules", args: [BODY], method: "POST", path: "/transfer-rules", body: BODY },
  { fn: "patchTransferRulesById", args: [7, BODY], method: "PATCH", path: "/transfer-rules/7", body: BODY },
  { fn: "deleteTransferRulesById", args: [7], method: "DELETE", path: "/transfer-rules/7" },
  { fn: "postTransferRulesApply", args: ["?a=1", BODY], method: "POST", path: "/transfer-rules/apply", query: "?a=1", body: BODY },
])
