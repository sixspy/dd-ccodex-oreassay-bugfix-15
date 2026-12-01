window.OAHistory = {
  props: ["refreshKey"],
  data() { return { timeline: null, err: "", tab: "changes" }; },
  watch: { refreshKey() { this.load(); } },
  async mounted() { await this.load(); },
  methods: {
    async load() {
      try { this.timeline = await OAApi.timeline(); this.err = ""; }
      catch (e) { this.err = e.message; }
    },
    fmtTs(ts) { if (!ts) return "—"; return new Date(ts * 1000).toLocaleString("zh-CN"); },
    // BUGFIX-15 修复：争用痕独立成行，禁与占成 success 同绿。
    outcomeLabel(row) { return row.outcome === "contention" ? "争用痕" : "占成"; }
  },
  template: `
  <div class="view-history">
    <h2 class="section-title">变更与审计时间线</h2>
    <div class="msg err" v-if="err">{{ err }}</div>
    <div class="tabs" v-if="timeline">
      <button type="button" :class="{'active': tab==='changes'}" @click="tab='changes'">字段变更</button>
      <button type="button" :class="{'active': tab==='audits'}" @click="tab='audits'">审计动作</button>
    </div>
    <table class="data-table" v-show="timeline && tab==='changes'">
      <thead><tr><th>实体</th><th>字段</th><th>旧值</th><th>新值</th><th>操作者</th><th>时间</th></tr></thead>
      <tbody>
        <tr v-for="row in (timeline && timeline.changes) || []" :key="'c'+row.id">
          <td>{{ row.entity_type }}/{{ row.entity_id }}</td>
          <td>{{ row.field_name }}</td>
          <td>{{ row.old_value }}</td>
          <td>{{ row.new_value }}</td>
          <td>{{ row.actor }}</td>
          <td>{{ fmtTs(row.created_at) }}</td>
        </tr>
      </tbody>
    </table>
    <table class="data-table" v-show="timeline && tab==='audits'">
      <thead><tr><th>操作者</th><th>动作</th><th>目标</th><th>口径</th><th>占台者</th><th>说明</th><th>时间</th></tr></thead>
      <tbody>
        <tr v-for="row in (timeline && timeline.audits) || []" :key="'a'+row.id" :class="row.outcome === 'contention' ? 'row-contention' : ''">
          <td>{{ row.actor }}</td>
          <td>{{ row.action }}</td>
          <td>{{ row.target }}</td>
          <td><span class="badge" :class="row.outcome === 'contention' ? 'contention' : 'success'">{{ outcomeLabel(row) }}</span></td>
          <td>{{ row.holder || "—" }}</td>
          <td>{{ row.detail }}</td>
          <td>{{ fmtTs(row.created_at) }}</td>
        </tr>
      </tbody>
    </table>
    <p class="foot" v-if="timeline && tab==='audits'">争用痕为开批争用败方可稽记录，不占正式台、不充 success。</p>
  </div>`
};
