import { computeCoachingContext } from "./db.mjs";
import { initializeInsights, listBriefs, getExperiment, updateExperiment } from "./insights.mjs";
import manifest from "./extension.json" with { type: "json" };
import { createCoach, startServer } from "./server.mjs";
import { createSnapshotStore } from "./snapshots.mjs";
const [canvasDeclaration] = manifest.canvases;
function createUsageCanvas({ createCanvas, CanvasError, getSession, clock = () => /* @__PURE__ */ new Date() }) {
  initializeInsights();
  const servers = /* @__PURE__ */ new Map();
  const snapshots = createSnapshotStore({ clock, currentSessionId: () => getSession()?.sessionId || null });
  const coach = createCoach(getSession, (message, options) => getSession()?.log(message, options), { clock });
  coach.attachSnapshots(snapshots);
  const action = (handler) => async (ctx) => {
    try {
      return await handler(ctx);
    } catch (error) {
      throw new CanvasError(error.code || "chronicle_error", error.message);
    }
  };
  const actionHandlers = {
    get_stats: action((ctx) => snapshots.create(ctx.input?.range || "30")),
    get_usage_series: action((ctx) => snapshots.series(ctx.input)),
    get_model_usage: action((ctx) => snapshots.model(ctx.input)),
    get_session_usage: action((ctx) => snapshots.session(ctx.input)),
    refresh: action(() => {
      const stats = snapshots.create("all");
      return {
        sessions: stats.kpis.sessions,
        aiu: stats.kpis.aiu,
        generatedAt: stats.generatedAt,
        usageCoverage: stats.usageCoverage,
        latestBrief: listBriefs().briefs[0] || null
      };
    }),
    get_coaching_context: action(() => computeCoachingContext()),
    get_chronicle_capabilities: action(() => coach.capabilities()),
    save_daily_brief: action((ctx) => coach.saveBrief(ctx.input)),
    update_recommendation_status: action((ctx) => coach.updateStatus(
      ctx.input.date,
      ctx.input.recommendationId,
      ctx.input.status
    )),
    get_insight_history: action(() => listBriefs()),
    get_experiment: action((ctx) => getExperiment(ctx.input.id)),
    update_experiment: action((ctx) => {
      const experiment = updateExperiment(ctx.input.id, ctx.input.update);
      coach.changed();
      return experiment;
    })
  };
  return createCanvas({
    ...canvasDeclaration,
    actions: canvasDeclaration.actions.map((declaredAction) => ({
      ...declaredAction,
      handler: actionHandlers[declaredAction.name]
    })),
    open: async (ctx) => {
      let entry = servers.get(ctx.instanceId);
      if (!entry) {
        entry = await startServer(
          coach,
          (message, options) => getSession()?.log(message, options),
          snapshots
        );
        servers.set(ctx.instanceId, entry);
      }
      const url = new URL(entry.url);
      if (ctx.input?.range) url.searchParams.set("range", ctx.input.range);
      return { title: "My AI Usage", url: url.href };
    },
    onClose: async (ctx) => {
      const entry = servers.get(ctx.instanceId);
      if (!entry) return;
      servers.delete(ctx.instanceId);
      entry.server.closeAllConnections();
      await new Promise((resolve, reject) => entry.server.close((error) => error ? reject(error) : resolve()));
    }
  });
}
export {
  createUsageCanvas
};
