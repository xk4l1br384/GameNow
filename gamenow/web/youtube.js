// Controller-first YouTube player setup and 3-choice recovery logic.
// Pure module tested directly in Node and shared by app.js.
(function (root) {
  function failureTitle(reason) {
    if (reason === 'early_exit' || reason === 'timeout' || reason === 'launch_failed') {
      return 'VacuumTube did not start';
    }
    return 'VacuumTube is not set up';
  }

  function failureMessage(reason) {
    if (reason === 'unset') {
      return 'Choose where VacuumTube.exe is installed on this PC, or open YouTube in GameNow’s website window instead.';
    }
    if (reason === 'missing' || reason === 'not_file') {
      return 'VacuumTube was not found at the saved location. Set it up again or open YouTube in GameNow’s website window.';
    }
    if (reason === 'remote') {
      return 'VacuumTube must be on a local drive on this PC. Set it up again or open YouTube in GameNow’s website window.';
    }
    if (reason === 'wrong_exe') {
      return 'The saved file is not VacuumTube.exe. Set it up again or open YouTube in GameNow’s website window.';
    }
    if (reason === 'early_exit') {
      return 'VacuumTube closed before its window appeared. Try setting it up again, or open YouTube in GameNow’s website window.';
    }
    if (reason === 'timeout') {
      return 'VacuumTube may still be starting, or did not show its window in time. Set up VacuumTube again, or open YouTube in GameNow’s website window.';
    }
    return 'GameNow could not start VacuumTube. Check your setup, or open YouTube in GameNow’s website window.';
  }

  function setupChoices() {
    return [
      { id: 'setup', label: 'Set up VacuumTube' },
      { id: 'browser', label: 'Open in browser' },
      { id: 'back', label: 'Back' },
    ];
  }

  function playerEntries(info) {
    const data = info || {};
    const player = data.player || 'edge_tv';
    const pathStatus = data.pathStatus || 'unset';
    const entries = [
      { id: 'action:youtube-player:edge_tv', label: 'TV interface (Edge)', value: player === 'edge_tv' ? 'Selected' : '' },
      { id: 'action:youtube-player:website', label: 'Website', value: player === 'website' ? 'Selected' : '' },
      { id: 'action:youtube-player:vacuumtube', label: 'VacuumTube (optional)', value: player === 'vacuumtube' ? 'Selected' : '' },
      {
        id: 'action:youtube-vacuumtube-browse',
        label: 'Choose VacuumTube.exe',
        value: pathStatus === 'ok' ? 'VacuumTube.exe ready' : (pathStatus === 'missing' ? 'Missing — choose again' : 'Not set'),
      },
    ];
    if (data.detected && pathStatus !== 'ok') {
      entries.push({ id: 'action:youtube-vacuumtube-detect', label: 'Find installed VacuumTube', value: 'Found' });
    }
    entries.push({ id: '', label: 'Close' });
    return entries;
  }

  function playerNote(info) {
    if (info && info.player === 'vacuumtube') {
      return 'GameNow opens VacuumTube fullscreen from the YouTube tile and switches already-open windows to fullscreen. Also turn on Fullscreen inside VacuumTube settings as a fallback, and you can hide any duplicate VacuumTube Program tile.';
    }
    return 'TV interface opens YouTube’s big-screen layout in Edge; Website opens regular YouTube in GameNow’s website window.';
  }

  const api = { failureTitle, failureMessage, setupChoices, playerEntries, playerNote };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_YOUTUBE = api;
})(typeof window !== 'undefined' ? window : globalThis);
