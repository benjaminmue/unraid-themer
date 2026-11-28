<?php
/* Themes added from the store or by URL: which registry entry a download
 * belongs to, whether the file that arrived is the one the registry lists,
 * and the buttons that remove such a theme again.
 *
 * test/test_store_rules.py runs these against tampered downloads, broken
 * index entries and hostile file names. */

// A registry file name: it ends up in a download URL and a flash path.
const THEMER_STORE_FILE = '/^[a-z0-9-]+\.css$/';

// The index entry for $file, or null when the index does not list it (or is
// missing, or the entry's name is not a plain registry file name).
function themer_store_entry($index, $file) {
    foreach ((is_array($index) ? ($index['themes'] ?? []) : []) as $t) {
        $f = is_array($t) ? ($t['file'] ?? null) : null;
        if (is_string($f) && $f === $file && preg_match(THEMER_STORE_FILE, $f)) return $t;
    }
    return null;
}

// "" when $raw is byte for byte the file the index entry describes, otherwise
// why not. The index and the file are separate requests; a file that changed
// in between, arrived cut short or was swapped does not match its checksum.
function themer_store_verify($raw, $entry) {
    $want = is_array($entry) && is_string($entry['sha256'] ?? null) ? strtolower($entry['sha256']) : '';
    if (!preg_match('/^[0-9a-f]{64}$/', $want)) return "the store index has no checksum for it";
    if (!hash_equals($want, hash('sha256', (string) $raw))) return "the download does not match its checksum in the store index";
    return "";
}

// A submit button that removes the user-added theme $stem after a confirm.
// The file name comes from the flash drive, so it only ever appears as
// escaped attribute text: the question sits in data-confirm and the page
// script reads it as a string, never inside an inline handler.
function themer_remove_button($stem, $text, $verb, $style) {
    $e = fn($s) => htmlspecialchars((string) $s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    return "<button type='submit' name='remove_preset' value='" . $e($stem) . "'"
        . " data-confirm='" . $e("$verb $stem?") . "' style='" . $e($style) . "'>" . $e($text) . "</button>";
}
