import { mutation, query } from "./_generated/server";
import { v } from "convex/values";

export const upsertTaskStats = mutation({
  args: {
    task: v.string(),
    domain: v.string(),
    success: v.boolean(),
    nowMs: v.number(),
  },
  handler: async (ctx, args) => {
    const existing = await ctx.db
      .query("taskStats")
      .filter((q) =>
        q.and(
          q.eq(q.field("task"), args.task),
          q.eq(q.field("domain"), args.domain)
        )
      )
      .first();

    if (existing) {
      await ctx.db.patch(existing._id, {
        runCount: existing.runCount + 1,
        successCount: existing.successCount + (args.success ? 1 : 0),
        lastRunAt: args.nowMs,
      });
    } else {
      await ctx.db.insert("taskStats", {
        task: args.task,
        domain: args.domain,
        runCount: 1,
        successCount: args.success ? 1 : 0,
        lastRunAt: args.nowMs,
      });
    }
  },
});

export const listTaskStats = query({
  args: {},
  handler: async (ctx) => {
    return await ctx.db.query("taskStats").collect();
  },
});
