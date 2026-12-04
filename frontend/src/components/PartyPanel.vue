<template>
  <div class="party-drawer">
    <div class="party-head">
      <div>
        <h3>🎯 附近拼局</h3>
        <div class="party-sub">7 类活动 · 准入条件 · 席位 · 独立房间 · 距离</div>
      </div>
      <button class="party-close" @click="$emit('close')">×</button>
    </div>

    <!-- 主 tab：拼局大厅 / 我的房间 -->
    <div class="party-mode">
      <button :class="{ active: mode === 'hall' }" @click="mode = 'hall'">🏠 拼局大厅</button>
      <button :class="{ active: mode === 'room' }" @click="mode = 'room'">
        💬 我的房间 <span v-if="myParties.length" class="mode-badge">{{ myParties.length }}</span>
      </button>
    </div>

    <!-- ================= 大厅 ================= -->
    <template v-if="mode === 'hall'">
      <div class="smoke-filter">
        <span class="smoke-label">模式</span>
        <button v-for="m in modeFilters" :key="m.value" class="smoke-chip"
                :class="{ active: partyMode === m.value }" @click="setMode(m.value)">{{ m.label }}</button>
        <span class="smoke-label" style="margin-left:10px">抽烟</span>
        <button v-for="f in smokingFilters" :key="f.value" class="smoke-chip"
                :class="{ active: smoking === f.value }" @click="setSmoking(f.value)">{{ f.label }}</button>
        <span class="smoke-label" style="margin-left:10px">排序</span>
        <button v-for="s in sortOptions" :key="s.value" class="smoke-chip"
                :class="{ active: sortBy === s.value }" @click="sortBy = s.value">{{ s.label }}</button>
        <span class="smoke-count">{{ filtered.length }} 局</span>
      </div>

      <div class="party-tabs">
        <button class="party-tab" :class="{ active: activeType === 'all' }" @click="setType('all')">全部</button>
        <button v-for="t in types" :key="t.type" class="party-tab"
                :class="{ active: activeType === t.type }" @click="setType(t.type)">{{ t.icon }} {{ t.name }}</button>
      </div>

      <div class="party-body">
        <button class="create-toggle" @click="showCreate = !showCreate">
          {{ showCreate ? '收起发布表单' : '＋ 发起一个新拼局' }}
        </button>
        <div v-if="showCreate" class="create-form">
          <div class="form-row">
            <label>活动类型</label>
            <select v-model="form.type" @change="onTypeChange">
              <option v-for="t in types" :key="t.type" :value="t.type">{{ t.icon }} {{ t.name }}</option>
            </select>
          </div>
          <div class="form-row">
            <label>拼局模式</label>
            <div class="mode-radio">
              <button v-for="m in PARTY_MODES" :key="m.value" :class="{ on: form.mode === m.value }"
                      @click="form.mode = m.value" :title="m.desc">{{ m.label }}</button>
            </div>
            <div class="mode-hint">💡 {{ modeMeta(form.mode).desc }}</div>
          </div>
          <div class="form-row">
            <label>标题</label>
            <input v-model="form.title" :placeholder="currentType.desc" />
          </div>
          <div class="form-row">
            <label>拼局描述 <span class="label-hint">（选填，让队友更了解这局）</span></label>
            <textarea v-model="form.description" class="desc-input" maxlength="500" rows="2"
                      placeholder="例如：集合点在南门，AA 已订好包间，欢迎自带零食～"></textarea>
            <div class="char-count">{{ form.description.length }}/500</div>
          </div>
          <div class="form-row grid2">
            <div>
              <label>开启时间</label>
              <input v-model="form.startLocal" type="datetime-local" />
            </div>
            <div>
              <label>持续时长（1-3 小时）</label>
              <select v-model.number="form.duration_h">
                <option v-for="h in DURATION_OPTIONS" :key="h" :value="h">{{ h }} 小时</option>
              </select>
            </div>
          </div>
          <div class="form-row grid2">
            <div>
              <label>目标席位</label>
              <input v-model.number="form.capacity" type="number" min="2" max="50" />
            </div>
            <div v-if="currentType.aa">
              <label>AA 总额 (¥)</label>
              <input v-model.number="form.aa_total" type="number" min="0" step="10" />
            </div>
            <div v-else>
              <label>人均</label>
              <input value="免费" disabled />
            </div>
          </div>
          <div class="form-row">
            <label>📍 拼局地点（地图搜索 / 定位）</label>
            <LocationPicker v-model="form.poi_id" :center="[me.lng || 121.4737, me.lat || 31.2304]"
                            @pick="onPickLocation" />
          </div>
          <div class="form-row smoke-row">
            <label>是否抽烟</label>
            <div class="smoke-radio">
              <button :class="{ on: form.smoking === false }" @click="form.smoking = false">🚭 无烟局</button>
              <button :class="{ on: form.smoking === true }" @click="form.smoking = true">🚬 可抽烟</button>
            </div>
          </div>

          <!-- 准入条件 -->
          <div class="cond-box">
            <div class="cond-title">🚧 准入限制 <span>（留空即不限）</span></div>
            <div class="form-row grid2">
              <div>
                <label>年龄下限</label>
                <input v-model.number="form.conditions.age_min" type="number" min="0" max="100" placeholder="不限" />
              </div>
              <div>
                <label>年龄上限</label>
                <input v-model.number="form.conditions.age_max" type="number" min="0" max="100" placeholder="不限" />
              </div>
            </div>
            <div class="form-row">
              <label>性别要求</label>
              <select v-model="form.conditions.gender">
                <option v-for="g in GENDERS" :key="g.value" :value="g.value">{{ g.label }}</option>
              </select>
            </div>
            <div class="form-row">
              <label>星座（可多选）</label>
              <div class="chip-multi">
                <button v-for="z in ZODIACS" :key="z" :class="{ on: form.conditions.zodiacs.includes(z) }"
                        @click="toggleIn(form.conditions.zodiacs, z)">{{ z.replace('座', '') }}</button>
              </div>
            </div>
            <div class="form-row">
              <label>居住身份（可多选）</label>
              <div class="chip-multi">
                <button v-for="r in RESIDENTS" :key="r.value" :class="{ on: form.conditions.residents.includes(r.value) }"
                        @click="toggleIn(form.conditions.residents, r.value)">{{ r.label }}</button>
              </div>
            </div>
            <div class="form-row switch-row">
              <label>加入需我审批（先聊再决定）</label>
              <button class="mini-switch" :class="{ on: form.conditions.need_approval }"
                      @click="form.conditions.need_approval = !form.conditions.need_approval">
                {{ form.conditions.need_approval ? '开启' : '关闭' }}
              </button>
            </div>
          </div>

          <div v-for="(fld, i) in currentType.fields" :key="fld" class="form-row">
            <label>{{ fld }}</label>
            <input v-model="form.extra[fld]" :placeholder="`填写${fld}`" />
          </div>
          <button class="submit-party" @click="submit">发布拼局</button>
        </div>

        <!-- 审批申请提示（发起人可见） -->
        <div v-if="pendingApplicants.length" class="apply-box">
          <div class="apply-title">📥 有 {{ pendingApplicants.length }} 人申请加入（需你审批）</div>
          <div v-for="a in pendingApplicants" :key="a.member_id" class="apply-item">
            <div class="apply-who">{{ avatarEmoji(a.avatar) }} {{ a.nickname }}
              <span class="apply-profile">{{ profileText(a.profile) }}</span>
            </div>
            <div v-if="a.message" class="apply-msg">“{{ a.message }}”</div>
            <div class="apply-actions">
              <button @click="$emit('open-room', a.party_id)">💬 发起聊天</button>
              <button class="ok" @click="$emit('approve', { partyId: a.party_id, memberId: a.member_id })">✓ 通过</button>
              <button class="no" @click="$emit('reject', { partyId: a.party_id, memberId: a.member_id })">✗ 拒绝</button>
            </div>
          </div>
        </div>

        <div v-if="!filtered.length" class="party-empty">该筛选下暂无拼局，换个条件或自己发起一局</div>
        <div v-for="p in filtered" :key="p.id" class="party-card" :style="{ '--pc': typeMeta(p.type).color }">
          <div class="pc-top">
            <span class="pc-icon">{{ typeMeta(p.type).icon }}</span>
            <div class="pc-title-wrap">
              <div class="pc-title">{{ p.title }}</div>
              <div class="pc-meta">{{ typeMeta(p.type).name }} · 📍{{ p.poi_name || '人民广场' }}</div>
            </div>
            <span class="pc-smoke" :class="p.smoking ? 'yes' : 'no'">{{ p.smoking ? '🚬' : '🚭' }}</span>
          </div>
          <div v-if="p.description" class="pc-desc">{{ p.description }}</div>
          <div class="pc-slot">
            <span class="pc-mode" :class="p.mode || 'realtime'">{{ modeMeta(p.mode).icon }} {{ modeMeta(p.mode).label.replace(/^\S+\s/, '') }}</span>
            <span class="pc-time">🕐 {{ slotText(p) }}</span>
            <span v-if="modeOf(p) === 'realtime'" class="pc-dist" :class="{ far: distFromMe(p) > 50 }">
              📍 {{ distFromMe(p) == null ? '待定位' : distFromMe(p) + 'km' }}
            </span>
            <span v-else class="pc-dist any">🌐 不限区域</span>
          </div>
          <div v-if="hasConditions(p)" class="pc-cond">🚧 {{ condText(p) }}</div>
          <div class="pc-progress">
            <div class="pc-bar"><div class="pc-bar-fill" :style="{ width: Math.min(100, p.joined / p.capacity * 100) + '%' }"></div></div>
            <span class="pc-slots">{{ p.joined }}/{{ p.capacity }} 席</span>
          </div>
          <div class="pc-info">
            <span v-if="p.aa_total > 0" class="pc-aa">单席 ¥{{ p.aa_each }}<i>总额 ¥{{ p.aa_total }}</i></span>
            <span v-else class="pc-aa free">免费活动 · 实时组队</span>
            <span class="pc-host">发起人 {{ p.creator_name }}</span>
          </div>
          <div v-if="p.status === 'full' && mySeatsIn(p)" class="dist-strip">
            📍 成局 · 与队友距离：
            <span v-for="m in p.members.filter(x => x.user_id !== me.id)" :key="m.id" class="dist-item">
              {{ m.nickname }} {{ distText(m) }}
            </span>
          </div>
          <div class="pc-bottom">
            <div class="pc-members">
              <span v-for="(m, i) in p.members.slice(0, 5)" :key="i" class="pc-avatar" :title="m.nickname">
                {{ avatarEmoji(m.avatar) }}<i v-if="m.seats > 1">×{{ m.seats }}</i>
              </span>
              <span v-if="p.members.length > 5" class="pc-more">+{{ p.members.length - 5 }}</span>
            </div>
            <div class="pc-actions">
              <button class="pc-room" @click="$emit('open-room', p.id)">💬 房间</button>
              <button v-if="isCreator(p)" class="pc-edit" @click="openEdit(p)">⚙ 条件</button>
              <button v-if="p.status !== 'full'" class="pc-join" @click="openJoin(p)">加入</button>
              <button v-else class="pc-join full" disabled>已成局</button>
            </div>
          </div>
        </div>
      </div>
    </template>

    <!-- ================= 我的房间 ================= -->
    <template v-else>
      <div class="room-picker">
        <label>选择拼局房间</label>
        <select :value="activeRoomId" @change="selectRoom($event.target.value)">
          <option value="">— 选择我参与的拼局 —</option>
          <option v-for="p in myParties" :key="p.id" :value="p.id">{{ p.title }}</option>
        </select>
      </div>
      <div v-if="!activeRoomId" class="room-empty">加入或发起一个拼局后，这里会出现它的独立聊天房间；成局后可互看距离。</div>
      <template v-else>
        <div class="room-head">
          <div>{{ roomParty?.title }}</div>
          <span class="room-status">{{ roomParty?.status === 'full' ? '✅ 已成局' : `⏳ ${roomParty?.joined}/${roomParty?.capacity} 席` }}</span>
        </div>
        <div v-if="roomParty?.description" class="room-desc">📝 {{ roomParty.description }}</div>
        <div class="room-actions">
          <button class="room-share-btn" @click="$emit('share-party', roomParty)">🔗 分享到频道</button>
          <button class="room-leave-btn" @click="$emit('leave-room', activeRoomId)">🚪 退出房间</button>
          <button v-if="myRoomRole === 'member'" class="room-quit-btn" @click="$emit('quit-party', roomParty)">
            退出拼局{{ quitWarn(roomParty) ? '（将扣分）' : '' }}
          </button>
        </div>
        <div v-if="quitWarn(roomParty)" class="quit-warn">⚠ 已成团超过 8 分钟且未签到，现在退出拼局扣 10 信誉分</div>

        <!-- ============ 赴约流程状态机 ============ -->
        <div v-if="roomParty" class="attend-box" :class="'phase-' + phaseOf(roomParty)">
          <div class="attend-head">
            <span class="attend-title">🗳️ 赴约流程</span>
            <span class="attend-phase">{{ phaseLabel(phaseOf(roomParty)) }}</span>
          </div>

          <!-- 未发起 -->
          <template v-if="phaseOf(roomParty) === 'none'">
            <div class="attend-hint">满员后房主可发起赴约投票；满员 8 分钟仍未发起将自动发起。</div>
            <button v-if="isHost(roomParty)" class="attend-primary" :disabled="roomParty.status !== 'full'"
                    @click="$emit('start-vote', roomParty.id)">🗳️ 发起赴约投票</button>
            <div v-else class="attend-wait">等待房主发起赴约投票…</div>
          </template>

          <!-- 投票中 -->
          <template v-else-if="phaseOf(roomParty) === 'voting'">
            <div class="vote-progress">
              <span>赞成 <b>{{ vs(roomParty).approve }}</b>/{{ vs(roomParty).total }}</span>
              <span>反对 <b>{{ vs(roomParty).reject }}</b></span>
              <span>未投 <b>{{ vs(roomParty).pending }}</b></span>
              <span class="vote-cd">⏱ {{ voteRemain(roomParty) }}</span>
            </div>
            <div class="vote-members">
              <div v-for="m in roomParty.members" :key="m.id" class="vote-row">
                <span>{{ avatarEmoji(m.avatar) }} {{ shortName(m) }}</span>
                <span class="vote-state" :class="m.vote">{{ voteLabel(m.vote) }}</span>
              </div>
            </div>
            <div v-if="myMemberIn(roomParty) && myMemberIn(roomParty).vote === 'pending'" class="vote-actions">
              <button class="vote-yes" @click="$emit('cast-vote', { partyId: roomParty.id, vote: 'approve' })">✓ 赞成</button>
              <button class="vote-no" @click="$emit('cast-vote', { partyId: roomParty.id, vote: 'reject' })">✗ 反对</button>
            </div>
            <div v-if="isHost(roomParty)" class="kick-list">
              <div class="kick-hint">未通过投票的成员（可移出，扣 10 信誉分、不计未赴约）：</div>
              <div v-for="m in kickable(roomParty)" :key="m.id" class="kick-row">
                <span>{{ avatarEmoji(m.avatar) }} {{ shortName(m) }} · {{ voteLabel(m.vote) }}</span>
                <button @click="$emit('kick-voter', { partyId: roomParty.id, memberId: m.id })">移出</button>
              </div>
              <div v-if="!kickable(roomParty).length" class="kick-none">全员已投赞成，暂无需移出</div>
            </div>
          </template>

          <!-- 赴约中 -->
          <template v-else-if="phaseOf(roomParty) === 'attending'">
            <div class="attend-hint">全员通过，进入赴约过程。到达目的地后自报，由发起人核验真伪。</div>
            <div class="arrive-list">
              <div v-for="m in roomParty.members" :key="m.id" class="arrive-row">
                <span>{{ avatarEmoji(m.avatar) }} {{ shortName(m) }}</span>
                <span class="arrive-state" :class="m.verified">
                  {{ m.verified === 'confirmed' ? '✅ 已赴约' : m.verified === 'rejected' ? '❌ 未赴约' : m.arrived ? '📍 已到达·待核验' : '⏳ 未到达' }}
                </span>
                <span v-if="m.arrived_at" class="arrive-time">{{ fmtTime(m.arrived_at) }}</span>
              </div>
            </div>
            <button v-if="myArrivable(roomParty)" class="attend-primary" @click="$emit('arrive', roomParty.id)">📍 我已到达目的地</button>
            <div v-if="isHost(roomParty)" class="verify-list">
              <div class="verify-hint">核验到达成员（确认赴约 / 判未赴约扣 15 分并计入记录）：</div>
              <div v-for="m in verifiable(roomParty)" :key="m.id" class="verify-row">
                <span>{{ avatarEmoji(m.avatar) }} {{ shortName(m) }} · 📍已到达</span>
                <div class="verify-btns">
                  <button class="v-yes" @click="$emit('verify', { partyId: roomParty.id, memberId: m.id, result: 'confirmed' })">✓ 真实赴约</button>
                  <button class="v-no" @click="$emit('verify', { partyId: roomParty.id, memberId: m.id, result: 'rejected' })">✗ 未赴约</button>
                </div>
              </div>
              <div v-if="!verifiable(roomParty).length" class="kick-none">暂无待核验成员</div>
            </div>
          </template>

          <!-- 已结算 -->
          <template v-else-if="phaseOf(roomParty) === 'settled'">
            <div class="attend-hint">🏁 赴约已结算</div>
            <div class="settle-summary">
              <span>✅ 赴约 {{ vs(roomParty).confirmed }}</span>
              <span>❌ 未赴约 {{ settledNoShow(roomParty) }}</span>
              <span v-if="failedReason(roomParty)" class="settle-fail">{{ failedReason(roomParty) }}</span>
            </div>
          </template>
        </div>

        <!-- 房间在线身份：拼团成员 vs 路人 -->
        <div class="occupants">
          <div class="occ-group">
            <div class="occ-title">🎯 拼团成员 <b>{{ roomMembers.length }}</b></div>
            <div class="occ-list">
              <span v-for="o in roomMembers" :key="o.id" class="occ-chip member" :title="`${o.nickname} · 占 ${o.seats} 席`">
                <span class="occ-badge">🎯</span>{{ avatarEmoji(o.avatar) }}{{ shortName(o) }}<i v-if="o.seats > 1">×{{ o.seats }}</i>
              </span>
              <span v-if="!roomMembers.length" class="occ-empty">暂无成员在线</span>
            </div>
          </div>
          <div class="occ-group">
            <div class="occ-title">👀 路人 <b>{{ roomPassersby.length }}</b></div>
            <div class="occ-list">
              <span v-for="o in roomPassersby" :key="o.id" class="occ-chip passerby" :title="o.nickname">
                <span class="occ-badge">👀</span>{{ avatarEmoji(o.avatar) }}{{ shortName(o) }}
              </span>
              <span v-if="!roomPassersby.length" class="occ-empty">暂无路人围观</span>
            </div>
          </div>
          <div v-if="myRoomRole" class="occ-mine">你在房间中的身份：<b :class="myRoomRole">{{ myRoomRole === 'member' ? '🎯 拼团成员' : '👀 路人（未加入此局）' }}</b></div>
        </div>
        <div v-if="roomParty?.status === 'full'" class="room-dist">
          <div class="room-dist-title">📍 成局成员距离（相对我）</div>
          <div v-for="m in roomParty.members.filter(x => x.user_id !== me.id)" :key="m.id" class="room-dist-row">
            <span>{{ avatarEmoji(m.avatar) }} {{ m.nickname }}</span>
            <b>{{ distText(m) }}</b>
          </div>
        </div>
        <div class="room-msgs">
          <div v-for="(m, i) in roomMessages" :key="i" class="room-msg" :class="[m.msg_type, { mine: m.user_id === me.id }]">
            <template v-if="m.msg_type === 'system'"><span class="sys-mark">系统</span> {{ m.content }}</template>
            <template v-else>
              <span class="msg-role" :class="roleOf(m.user_id)">{{ roleOf(m.user_id) === 'member' ? '🎯成员' : roleOf(m.user_id) === 'passerby' ? '👀路人' : '' }}</span>
              <b>{{ m.nickname }}：</b>{{ m.content }}
            </template>
          </div>
          <div v-if="!roomMessages.length" class="room-msg-empty">还没有消息，说句 hello 吧</div>
        </div>
        <div class="room-input">
          <input v-model="roomInput" placeholder="输入消息，Enter 发送" @keyup.enter="sendRoom" />
          <button @click="sendRoom">发送</button>
        </div>
      </template>
    </template>

    <!-- 加入弹层：席位 + 申请附言 -->
    <div v-if="joinTarget" class="modal-mask" @click.self="joinTarget = null">
      <div class="modal">
        <div class="modal-title">加入「{{ joinTarget.title }}」</div>
        <div class="join-rules">
          <div class="rule-line"><span class="rule-k">模式</span>{{ modeMeta(joinTarget.mode).label }} · {{ modeMeta(joinTarget.mode).desc }}</div>
          <div class="rule-line"><span class="rule-k">时段</span>{{ slotText(joinTarget) }}（{{ joinTarget.duration_h || 2 }} 小时）</div>
          <div v-if="modeOf(joinTarget) === 'realtime'" class="rule-line" :class="distFromMe(joinTarget) > 50 ? 'bad' : 'good'">
            <span class="rule-k">距离</span>{{ distFromMe(joinTarget) == null ? '等待定位…' : `你距此局 ${distFromMe(joinTarget)}km ${distFromMe(joinTarget) > 50 ? '· 超出 50km 不可加入' : '· 在 50km 内'}` }}
          </div>
          <div v-else class="rule-line good"><span class="rule-k">距离</span>预约局不限区域，可远程加入</div>
          <div v-if="slotConflict(joinTarget)" class="rule-line bad">
            <span class="rule-k">冲突</span>与你的「{{ slotConflict(joinTarget) }}」时段重叠，只能参加一个
          </div>
        </div>
        <div class="form-row">
          <label>占几个席位（最多 3，可帮朋友占位）</label>
          <div class="seat-picker">
            <button v-for="n in 3" :key="n" :class="{ on: joinSeats === n }" @click="joinSeats = n">{{ n }} 席</button>
          </div>
        </div>
        <div class="form-row">
          <label>给发起人的话（可选）</label>
          <input v-model="joinMessage" placeholder=" hi，我想加入～" />
        </div>
        <div v-if="!profileComplete" class="modal-tip">⚠ 你还没填完整画像（年龄/性别/星座/身份），带限制的拼局可能拒绝你。<a @click="$emit('open-profile')">去完善</a></div>
        <div class="modal-actions">
          <button @click="joinTarget = null">取消</button>
          <button class="primary" :disabled="joinBlocked(joinTarget)" @click="confirmJoin">确认加入</button>
        </div>
      </div>
    </div>

    <!-- 改条件弹层（发起人） -->
    <div v-if="editTarget" class="modal-mask" @click.self="editTarget = null">
      <div class="modal">
        <div class="modal-title">修改「{{ editTarget.title }}」准入条件</div>
        <div class="modal-warn">保存后立即校验现有成员，不符合条件的人将自动退出，并弹出全员可见提示。</div>
        <div class="form-row grid2">
          <div><label>年龄下限</label><input v-model.number="editForm.age_min" type="number" min="0" placeholder="不限" /></div>
          <div><label>年龄上限</label><input v-model.number="editForm.age_max" type="number" min="0" placeholder="不限" /></div>
        </div>
        <div class="form-row">
          <label>性别要求</label>
          <select v-model="editForm.gender">
            <option v-for="g in GENDERS" :key="g.value" :value="g.value">{{ g.label }}</option>
          </select>
        </div>
        <div class="form-row">
          <label>星座（可多选）</label>
          <div class="chip-multi">
            <button v-for="z in ZODIACS" :key="z" :class="{ on: editForm.zodiacs.includes(z) }"
                    @click="toggleIn(editForm.zodiacs, z)">{{ z.replace('座', '') }}</button>
          </div>
        </div>
        <div class="form-row">
          <label>居住身份（可多选）</label>
          <div class="chip-multi">
            <button v-for="r in RESIDENTS" :key="r.value" :class="{ on: editForm.residents.includes(r.value) }"
                    @click="toggleIn(editForm.residents, r.value)">{{ r.label }}</button>
          </div>
        </div>
        <div class="form-row switch-row">
          <label>加入需我审批</label>
          <button class="mini-switch" :class="{ on: editForm.need_approval }"
                  @click="editForm.need_approval = !editForm.need_approval">{{ editForm.need_approval ? '开启' : '关闭' }}</button>
        </div>
        <div class="modal-actions">
          <button @click="editTarget = null">取消</button>
          <button class="primary" @click="confirmEdit">保存并校验成员</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue'
import { PARTY_TYPES, PARTY_TYPE_MAP, SMOKING_FILTERS, PARTY_MODES, PARTY_MODE_MAP, DURATION_OPTIONS,
         GENDERS, ZODIACS, RESIDENTS, genderLabel, residentLabel, distanceKm } from '../config'
import LocationPicker from './LocationPicker.vue'

const props = defineProps({
  parties: { type: Array, default: () => [] },
  pois: { type: Array, default: () => [] },
  types: { type: Array, default: () => PARTY_TYPES },
  me: { type: Object, default: () => ({}) },
  roomMessages: { type: Array, default: () => [] },
  activeRoomId: { type: String, default: '' },
  applyEvents: { type: Array, default: () => [] },
  roomOccupants: { type: Array, default: () => [] },
  myRoomRole: { type: String, default: '' },
  // 每次 +1 强制切回“我的房间”页：解决重复点同一个拼局时 activeRoomId 不变、watch 不触发
  roomFocusTick: { type: Number, default: 0 },
})
const emit = defineEmits([
  'close', 'create', 'join', 'locate', 'toast', 'open-room', 'select-room',
  'send-room', 'approve', 'reject', 'edit-conditions', 'open-profile',
  'leave-room', 'quit-party', 'share-party',
  'start-vote', 'cast-vote', 'kick-voter', 'arrive', 'verify',
])

const mode = ref('hall')
const activeType = ref('all')
const smoking = ref('all')
const sortBy = ref('time')     // time 时间优先 / distance 距离优先 / newest 最新
const sortOptions = [
  { value: 'time', label: '⏰ 时间' },
  { value: 'distance', label: '📍 距离' },
  { value: 'newest', label: '🆕 最新' },
]
const partyMode = ref('all')   // all / realtime / reserved
const modeFilters = [{ value: 'all', label: '全部' }, ...PARTY_MODES]
const showCreate = ref(false)
const smokingFilters = SMOKING_FILTERS
const joinTarget = ref(null)
const joinSeats = ref(1)
const joinMessage = ref('')
const editTarget = ref(null)
const roomInput = ref('')

const blankConditions = () => ({ age_min: 0, age_max: 0, gender: '', zodiacs: [], residents: [], need_approval: false })
function localNowPlus(h) {
  const d = new Date(Date.now() + h * 3600 * 1000)
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 16)
}
const form = reactive({
  type: 'food_combo', title: '', description: '', capacity: 4, aa_total: 180,
  smoking: false, poi_id: '', poi_name: '', lng: null, lat: null,
  extra: {}, conditions: blankConditions(),
  mode: 'realtime', startLocal: localNowPlus(1), duration_h: 2,
})
// 高德搜索/定位选点回填：poi_id 是高德 POI id（非场景点），坐标直接落到局上
function onPickLocation(p) {
  form.poi_name = p?.poi_name || ''
  form.lng = p?.lng ?? null
  form.lat = p?.lat ?? null
}
const editForm = reactive(blankConditions())

const types = computed(() => props.types.length ? props.types : PARTY_TYPES)
const currentType = computed(() => PARTY_TYPE_MAP[form.type] || PARTY_TYPES[0])
const filtered = computed(() => {
  const list = props.parties.filter(p => {
    if (activeType.value !== 'all' && p.type !== activeType.value) return false
    if (smoking.value === 'no' && p.smoking) return false
    if (smoking.value === 'yes' && !p.smoking) return false
    if (partyMode.value !== 'all' && modeOf(p) !== partyMode.value) return false
    return true
  })
  const cancelled = p => p.status === 'cancelled'
  if (sortBy.value === 'distance') {
    return [...list].sort((a, b) => (cancelled(a) - cancelled(b)) || ((distFromMe(a) ?? 9999) - (distFromMe(b) ?? 9999)))
  }
  if (sortBy.value === 'newest') {
    return [...list].sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''))
  }
  // time：即将开始的在前，已开始/无时间的沉底
  const nowS = new Date().toISOString()
  return [...list].sort((a, b) => {
    if (cancelled(a) !== cancelled(b)) return cancelled(a) ? 1 : -1
    const pa = a.start_at && a.start_at >= nowS ? 0 : 1
    const pb = b.start_at && b.start_at >= nowS ? 0 : 1
    if (pa !== pb) return pa - pb
    return (a.start_at || '9999').localeCompare(b.start_at || '9999')
  })
})
const myParties = computed(() => props.parties.filter(p =>
  p.creator_id === props.me.id || (p.members || []).some(m => m.user_id === props.me.id)
))
const roomParty = computed(() => props.parties.find(p => p.id === props.activeRoomId))
const roomMembers = computed(() => props.roomOccupants.filter(o => o.role === 'member'))
const roomPassersby = computed(() => props.roomOccupants.filter(o => o.role === 'passerby'))
// 成团超过 8 分钟且我未签到 → 退出拼局会扣分，提前警示
function quitWarn(p) {
  if (!p || !p.formed_at) return false
  const mins = (Date.now() - new Date(p.formed_at).getTime()) / 60000
  if (mins <= 8) return false
  const mine = (p.members || []).find(m => m.user_id === props.me.id)
  return !mine || !mine.attendance || mine.attendance === 'pending'
}
// ============ 赴约流程辅助 ============
function phaseOf(p) { return (p && p.attendance_phase) || 'none' }
function phaseLabel(phase) {
  return { none: '未发起', voting: '🗳️ 投票中', attending: '🤝 赴约中', settled: '🏁 已结算' }[phase] || phase
}
function isHost(p) { return !!(p && p.creator_id === props.me.id && props.me.id) }
function vs(p) {
  return p?.vote_summary || { total: 0, approve: 0, reject: 0, pending: 0, arrived: 0, confirmed: 0 }
}
function voteLabel(v) { return { approve: '赞成', reject: '反对', pending: '未投' }[v] || '未投' }
function myMemberIn(p) { return (p?.members || []).find(m => m.user_id === props.me.id) }
function kickable(p) { return (p?.members || []).filter(m => (m.vote || 'pending') !== 'approve') }
function myArrivable(p) {
  const m = myMemberIn(p)
  return !!m && !m.arrived && (m.verified || 'pending') === 'pending'
}
function verifiable(p) { return (p?.members || []).filter(m => m.arrived && (m.verified || 'pending') === 'pending') }
function settledNoShow(p) { return (p?.members || []).filter(m => m.attendance === 'no_show').length }
function failedReason(p) { return (p?.extra || {}).vote_failed_reason || '' }
function voteRemain(p) {
  if (!p?.vote_deadline) return '—'
  const ms = new Date(p.vote_deadline).getTime() - Date.now()
  if (ms <= 0) return '已截止'
  const s = Math.floor(ms / 1000)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}
function fmtTime(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}
// 消息发言者身份：优先房间实时占用者，其次用拼局成员名单兜底
function roleOf(userId) {
  const occ = props.roomOccupants.find(o => o.id === userId)
  if (occ) return occ.role
  const m = (roomParty.value?.members || []).find(x => x.user_id === userId)
  return m ? 'member' : ''
}
function shortName(o) {
  const n = o.nickname || '旅人'
  return n.length > 5 ? n.slice(0, 5) + '…' : n
}
const pendingApplicants = computed(() => {
  const list = []
  for (const ev of props.applyEvents || []) {
    if (ev.party?.creator_id === props.me.id && ev.applicant) list.push({ ...ev.applicant, party_id: ev.party.id })
  }
  return list
})
const profileComplete = computed(() => !!(props.me.age && props.me.gender && props.me.zodiac && props.me.resident))

function typeMeta(t) { return PARTY_TYPE_MAP[t] || { icon: '🎯', color: '#22D3EE', name: t } }
function modeOf(p) { return p?.mode || 'realtime' }
function modeMeta(m) { return PARTY_MODE_MAP[m || 'realtime'] || PARTY_MODE_MAP.realtime }
function avatarEmoji(a) { return { fox: '🦊', cat: '🐱', alien: '👽', robot: '🤖' }[a] || '🙂' }
function setType(t) { activeType.value = t }
function setSmoking(v) { smoking.value = v }
function setMode(v) { partyMode.value = v }

// 时段文本：把 ISO 时间格式化成 M月D日 HH:mm–HH:mm
function slotText(p) {
  if (!p.start_at) return '时段待定'
  const s = new Date(p.start_at)
  let e = p.end_at ? new Date(p.end_at) : new Date(s.getTime() + (p.duration_h || 2) * 3600 * 1000)
  const fmt = d => `${d.getMonth() + 1}月${d.getDate()}日 ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
  return `${fmt(s)}–${String(e.getHours()).padStart(2, '0')}:${String(e.getMinutes()).padStart(2, '0')}`
}
// 我到拼局的距离（km）
function distFromMe(p) {
  const d = distanceKm(props.me, p)
  return d == null ? null : Number(d)
}
// 我参与的其他局中，与该局时段重叠的局标题
function slotConflict(p) {
  if (!p.start_at) return ''
  const s = new Date(p.start_at).getTime()
  const e = p.end_at ? new Date(p.end_at).getTime() : s + (p.duration_h || 2) * 3600 * 1000
  const mine = props.parties.filter(x => x.id !== p.id && (
    x.creator_id === props.me.id || (x.members || []).some(m => m.user_id === props.me.id)
  ))
  for (const x of mine) {
    if (!x.start_at) continue
    const xs = new Date(x.start_at).getTime()
    const xe = x.end_at ? new Date(x.end_at).getTime() : xs + (x.duration_h || 2) * 3600 * 1000
    if (s < xe && xs < e) return x.title
  }
  return ''
}
// 是否禁止加入：实时局超 50km 或时段冲突
function joinBlocked(p) {
  if (!p) return false
  if (modeOf(p) === 'realtime' && distFromMe(p) != null && distFromMe(p) > 50) return true
  if (slotConflict(p)) return true
  return false
}
function toggleIn(arr, v) { const i = arr.indexOf(v); i >= 0 ? arr.splice(i, 1) : arr.push(v) }
function onTypeChange() {
  form.title = ''
  form.extra = {}
  form.capacity = currentType.value.type === 'mahjong' ? 4 : currentType.value.type === 'square_dance' ? 20 : 4
  form.aa_total = currentType.value.aa ? 180 : 0
}
function hasConditions(p) {
  const c = p.conditions || {}
  return !!(c.age_min || c.age_max || c.gender || (c.zodiacs || []).length || (c.residents || []).length || c.need_approval)
}
function condText(p) {
  const c = p.conditions || {}, parts = []
  if (c.age_min || c.age_max) parts.push(`${c.age_min || '?'}~${c.age_max || '?'}岁`)
  if (c.gender) parts.push(genderLabel(c.gender))
  if ((c.zodiacs || []).length) parts.push(c.zodiacs.map(z => z.replace('座', '')).join('/'))
  if ((c.residents || []).length) parts.push(c.residents.map(residentLabel).join('/'))
  if (c.need_approval) parts.push('需审批')
  return parts.join(' · ')
}
function profileText(pf) {
  if (!pf) return ''
  return [pf.age ? pf.age + '岁' : '', genderLabel(pf.gender), residentLabel(pf.resident)].filter(Boolean).join('·')
}
function isCreator(p) { return p.creator_id === props.me.id && !!props.me.id }
function mySeatsIn(p) { return (p.members || []).find(m => m.user_id === props.me.id) }
function distText(m) {
  const d = distanceKm(props.me, m)
  return d == null ? '—' : d + ' km'
}

async function submit() {
  if (!form.title.trim()) { emit('toast', '请填写拼局标题'); return }
  const payload = {
    type: form.type, title: form.title.trim(), description: form.description.trim(), poi_id: form.poi_id,
    poi_name: form.poi_name,
    lng: form.lng, lat: form.lat,   // 高德选点坐标：优先于"我的定位"落到局上
    capacity: form.capacity, aa_total: Number(form.aa_total) || 0,
    smoking: form.smoking, extra: { ...form.extra },
    mode: form.mode, duration_h: form.duration_h,
    start_at: form.startLocal ? new Date(form.startLocal).toISOString() : null,
    conditions: { ...form.conditions, zodiacs: [...form.conditions.zodiacs], residents: [...form.conditions.residents] },
  }
  let ok = true
  emit('create', payload, (success) => { ok = success !== false })
  await Promise.resolve()
  if (ok) {
    showCreate.value = false
    form.title = ''
    form.description = ''
    form.poi_id = ''
    form.poi_name = ''
    form.lng = null
    form.lat = null
    form.extra = {}
    form.conditions = blankConditions()
  }
}

function openJoin(p) {
  joinTarget.value = p
  joinSeats.value = 1
  joinMessage.value = ''
}
function confirmJoin() {
  const p = joinTarget.value
  if (joinBlocked(p)) {
    emit('toast', modeOf(p) === 'realtime' && distFromMe(p) > 50
      ? '实时局仅限 50km 内成员，你超出范围'
      : '你已有一个时段重叠的拼局，只能参加一个')
    return
  }
  joinTarget.value = null
  emit('join', p, { seats: joinSeats.value, message: joinMessage.value })
  emit('locate', p)
}
function openEdit(p) {
  editTarget.value = p
  const c = p.conditions || {}
  Object.assign(editForm, {
    age_min: c.age_min || 0, age_max: c.age_max || 0, gender: c.gender || '',
    zodiacs: [...(c.zodiacs || [])], residents: [...(c.residents || [])],
    need_approval: !!c.need_approval,
  })
}
function confirmEdit() {
  const p = editTarget.value
  editTarget.value = null
  emit('edit-conditions', {
    partyId: p.id, me: props.me,
    conditions: { ...editForm, zodiacs: [...editForm.zodiacs], residents: [...editForm.residents] },
  })
}
function selectRoom(id) { emit('select-room', id) }
function sendRoom() {
  const text = roomInput.value.trim()
  if (!text) return
  emit('send-room', { partyId: props.activeRoomId, content: text })
  roomInput.value = ''
}

watch(() => props.types, (ts) => {
  if (ts?.length && !form.title) onTypeChange()
}, { immediate: true })

// 外部点“房间”打开某拼局时，自动切到“我的房间”页
watch(() => props.activeRoomId, (id) => {
  if (id) mode.value = 'room'
}, { immediate: true })
watch(() => props.roomFocusTick, () => { mode.value = 'room' })
</script>
