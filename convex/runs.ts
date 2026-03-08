import { mutation, query } from "./_generated/server";
import { v } from "convex/values";

export const insertRun = mutation({
  args: {
    traceId: v.string(),
    task: v.string(),
    domain: v.string(),
    success: v.boolean(),
    partial: v.boolean(),
    stepCount: v.number(),
    successfulSteps: v.number(),
    failedSteps: v.number(),
    timestampMs: v.number(),
  },
  handler: async (ctx, args) => {
    await ctx.db.insert("runs", args);
  },
});

export const listRecentRuns = query({
  args: {
    limit: v.optional(v.number()),
    domain: v.optional(v.string()),
  },
  handler: async (ctx, args) => {
    const limit = args.limit ?? 20;
    let q = ctx.db.query("runs").order("desc");
    const results = await q.take(limit);
    if (args.domain) {
      return results.filter((r) => r.domain === args.domain);
    }
    return results;
  },
});
