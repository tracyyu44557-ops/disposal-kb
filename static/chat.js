/* 问答聊天界面：网站版和单文件版共用。
   KBChat({root, askFn, hot, initial})
   askFn(q) 返回 Promise，结果格式：
   {answers:[{title,url,heading,html,category,roles,pending}], lead:{text,title,url,heading}|null, related:[问题,...]} */
(function () {
  var esc = function (s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  };
  var chips = function (list) {
    return list.map(function (t) { return '<button type="button" class="chip" data-q="' + esc(t) + '">' + esc(t) + "</button>"; }).join("");
  };

  window.KBChat = function (opts) {
    var root = opts.root, askFn = opts.askFn, hot = opts.hot || [];
    root.innerHTML =
      '<div class="chat-head"><div><strong>处置中心知识库助手</strong><span>回答摘自知识库条目原文，并标明来源</span></div>' +
      '<button type="button" class="chat-clear">清空对话</button></div>' +
      '<div class="chat-log" aria-live="polite"></div>' +
      '<form class="chat-form"><input type="text" name="q" autocomplete="off" placeholder="输入你的问题，比如：谁能用快速结案？" aria-label="提问">' +
      '<button type="submit">发送</button></form>';
    var log = root.querySelector(".chat-log");
    var form = root.querySelector(".chat-form");
    var input = form.q;
    var busy = false;

    function scroll() { window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" }); }
    function add(cls, inner) {
      var el = document.createElement("div");
      el.className = "msg " + cls;
      el.innerHTML = cls === "bot" ? '<div class="avatar">助</div><div class="bubble">' + inner + "</div>" : '<div class="bubble">' + inner + "</div>";
      log.appendChild(el);
      scroll();
      return el;
    }
    function greet() {
      add("bot", "<p>你好，我是处置中心知识库助手。直接用一句话问我操作问题就行，我会从知识库里找出答案和依据。</p>" +
        (hot.length ? '<p class="hint">不知道问什么？点一个试试：</p><div class="chips">' + chips(hot) + "</div>" : ""));
    }

    function render(res) {
      if (!res.answers || !res.answers.length) {
        return "<p>知识库里暂时没有找到相关内容。可以换个说法再问，或者联系团队管理员补充。</p>" +
          (res.related && res.related.length ? '<p class="hint">你也可以问：</p><div class="chips">' + chips(res.related) + "</div>" : "");
      }
      var l = res.lead, a0 = res.answers[0], h = "";
      if (l) {
        h += '<div class="lead"><span class="tag">直接回答</span><p>' + esc(l.text) + '</p><div class="lead-src">来源：<a href="' + esc(l.url) + '">' +
          esc(l.title) + "</a> · " + esc(l.heading) + "</div></div>";
      }
      if (a0.pending) h += '<p class="notice">这条内容对应的功能还没有上线，上线后才生效。</p>';
      h += '<details class="evidence"><summary>查看完整依据（' + res.answers.length + " 处）</summary>";
      res.answers.forEach(function (a) {
        h += '<div class="ev"><div class="ev-from"><a href="' + esc(a.url) + '">' + esc(a.title) + "</a> · " + esc(a.heading) +
          '<span class="ev-meta">' + esc(a.category) + " · 适用：" + esc(a.roles) + "</span></div>" + a.html + "</div>";
      });
      h += "</details>";
      if (res.related && res.related.length) h += '<div class="related"><span>你可能还想问</span><div class="chips">' + chips(res.related) + "</div></div>";
      h += '<div class="fb">这个回答有帮助吗？<button type="button" data-fb="1">👍 有用</button><button type="button" data-fb="0">👎 没用</button></div>';
      return h;
    }

    function send(q) {
      q = (q || "").trim();
      if (!q || busy) return;
      busy = true;
      add("user", esc(q));
      input.value = "";
      var typing = add("bot", '<span class="typing"><i></i><i></i><i></i></span>');
      var t0 = Date.now();
      Promise.resolve(askFn(q)).then(function (res) {
        var wait = Math.max(0, 500 - (Date.now() - t0));
        setTimeout(function () {
          typing.querySelector(".bubble").innerHTML = render(res);
          busy = false;
          scroll();
        }, wait);
      }).catch(function () {
        typing.querySelector(".bubble").innerHTML = "<p>出错了，请刷新页面后重试。</p>";
        busy = false;
      });
    }

    form.addEventListener("submit", function (e) { e.preventDefault(); send(input.value); });
    log.addEventListener("click", function (e) {
      var c = e.target.closest("[data-q]");
      if (c) { send(c.getAttribute("data-q")); return; }
      var f = e.target.closest("[data-fb]");
      if (f) f.parentNode.innerHTML = "感谢反馈，我们会据此改进内容。";
    });
    root.querySelector(".chat-clear").addEventListener("click", function () { log.innerHTML = ""; greet(); });

    greet();
    if (opts.initial) send(opts.initial); else input.focus();
  };
})();
