window.OADashboard = {
  props: ["refreshKey"],
  data() { return { d: null, labs: null, err: "" }; },
  watch: { refreshKey() { this.load(); } },
  async mounted() { await this.load(); },
  methods: {
    // BUGFIX-15 修复：占台与争用痕分口径拉取，禁把败方痕算进占成。
    async load() {
      try {
        const [dash, benches] = await Promise.all([OAApi.dashboard(), OAApi.labs()]);
        this.d = dash;
        this.labs = benches;
        this.err = "";
      } catch (e) { this.err = e.message; }
    }
  },
  template: `
  <div class="view-dashboard">
    <h2 class="section-title">化验交割总览</h2>
    <div class="msg err" v-if="err">{{ err }}</div>
    <div class="grid-cards" v-if="d">
      <div class="stat" v-for="(v,k) in statMap" :key="k"><div class="k">{{ k }}</div><div class="v">{{ v }}</div></div>
    </div>
    <div class="panel" v-if="d">
      <h3>业务骨架</h3>
      <p>{{ d.skeleton }}</p>
      <h3>H3 备择写路径</h3>
      <ul><li v-for="(h,i) in d.h3_candidates" :key="i">{{ h }}</li></ul>
      <h3>矿批状态分布</h3>
      <div class="grid-cards">
        <div class="stat" v-for="(v,k) in d.lots_by_status" :key="k">
          <div class="k">{{ k }}</div><div class="v">{{ v }}</div>
        </div>
      </div>
      <h3>争用审计修锁口径</h3>
      <p class="foot">正式占台 {{ occupiedBenches }} 台 · 争用痕 {{ contentionTotal }} 条（败方可稽，零增正式 success）。</p>
    </div>
  </div>`,
  computed: {
    occupiedBenches() {
      if (!this.labs) return 0;
      return this.labs.filter((r) => !!r.lock_holder).length;
    },
    contentionTotal() {
      if (!this.labs) return 0;
      return this.labs.reduce((sum, r) => sum + (r.contention_count || 0), 0);
    },
    statMap() {
      if (!this.d) return {};
      const d = this.d;
      return {
        "矿山": d.mines,
        "矿批": d.ore_lots,
        "已封样": d.samples_sealed,
        "待封样": d.samples_draft,
        "正式证": d.official_grade_certs,
        "扣湿锁定": d.moisture_locked,
        "交割回写": d.settle_posted,
        "发运放行": d.ship_released,
        "在检批次": d.assay_running,
        "开放退样": d.open_rejects,
        "化验台": d.lab_benches,
      };
    },
  },
};
