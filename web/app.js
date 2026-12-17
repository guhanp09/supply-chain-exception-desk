(function () {
  'use strict';

  angular.module('supplyOps', []).controller('ReviewController', [
    '$http', '$window', function ($http, $window) {
      const vm = this;
      vm.loading = true;
      vm.cases = [];
      vm.filter = '';
      vm.roles = ['Planning', 'Procurement', 'Quality', 'Finance'];
      vm.tabs = ['Decision', 'Evidence', 'Agent review'];
      vm.tab = vm.tabs[0];

      function load(snapshot, previous) {
        vm.loading = false;
        vm.cases = snapshot.cases;
        vm.summary = snapshot.digest;
        vm.states = snapshot.states || {};
        vm.traces = Object.assign({}, snapshot.traces, vm.traces);
        vm.mode = snapshot.mode;
        vm.applyFilter(previous);
      }

      function message(response) {
        const detail = response.data && response.data.detail;
        return typeof detail === 'string' ? detail : 'The request could not be completed.';
      }

      vm.select = function (item) {
        if (!item) return;
        vm.current = item;
        vm.trace = vm.traces[item.id];
        vm.state = vm.states[item.id];
        vm.actor = item.owner;
        vm.reason = '';
        vm.notice = '';
        $window.history.replaceState(null, '', '#' + item.id);
      };

      vm.applyFilter = function (preferredId) {
        vm.visible = vm.cases.filter(item => !vm.filter || item.severity === vm.filter);
        const previous = preferredId || (vm.current && vm.current.id);
        vm.select(vm.visible.find(item => item.id === previous) || vm.visible[0]);
      };

      vm.analyse = function () {
        const id = vm.current.id;
        vm.analyzing = true;
        vm.error = '';
        $http.post('api/cases/' + id + '/analyse').then(function (response) {
          vm.traces[id] = response.data;
          if (vm.current.id === id) vm.trace = response.data;
        }, function (response) {
          vm.error = message(response);
        }).finally(function () {
          vm.analyzing = false;
        });
      };

      vm.decide = function (state) {
        const item = vm.current;
        if (!vm.reason || !vm.reason.trim() || vm.saving) return;
        vm.saving = true;
        vm.notice = '';
        const version = vm.state ? vm.state.version : 0;
        const command = {
          command_id: $window.crypto.randomUUID(), revision: item.revision, version: version,
          state: state, actor: vm.actor, reason: vm.reason.trim()
        };
        $http.post('api/cases/' + item.id + '/decision', command)
          .then(function () { return $http.get('api/bootstrap'); })
          .then(function (response) {
            load(response.data, vm.current.id);
            vm.notice = 'Decision recorded in the local audit log.';
          }, function (response) {
            vm.notice = message(response);
          }).finally(function () {
            vm.saving = false;
          });
      };

      vm.download = function () {
        const digest = vm.summary;
        const lines = [
          'Supply chain exception brief', 'Snapshot ' + vm.cases[0].as_of, '',
          'Critical cases ' + digest.critical + ' / Uncovered units ' + digest.uncovered,
          'Recovery pending ' + digest.pending_recovery + ' / Recovery approved ' + digest.approved_recovery,
          '', 'Decisions required'
        ];
        digest.attention.forEach(function (item) {
          lines.push(item.id + ' · ' + item.title, '  ' + item.decision + ' · ' + item.owner + ' · ' + item.due);
        });
        const url = $window.URL.createObjectURL(new Blob([lines.join('\n') + '\n'], {type: 'text/plain'}));
        const link = $window.document.createElement('a');
        link.href = url;
        link.download = 'supply-exception-brief.txt';
        link.click();
        $window.setTimeout(function () { $window.URL.revokeObjectURL(url); }, 1000);
      };

      const caseId = $window.location.hash.replace('#', '');
      const mode = $window.document.querySelector('meta[name="app-mode"]').content;
      $http.get(mode === 'local' ? 'api/bootstrap' : 'replay.json')
        .then(function (response) { load(response.data, caseId); })
        .catch(function () {
          vm.loading = false;
          vm.error = 'The planning snapshot could not be loaded.';
        });
    }
  ]);
})();
