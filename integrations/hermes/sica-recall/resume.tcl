source [file join [file dirname [info script]] .. .. .. core src rag conversation.tcl]
lassign $argv database profile server room actor delivery
set scope [list [list discord $profile $server] $room]
sqlite3 db $database -readonly 1
db timeout 1000
db transaction {
    set anchor [conversation::recall db $scope $delivery]
    if {$anchor eq {} || [dict get $anchor speaker] ne $actor ||
        [dict get $anchor provenance] ne "User_Input" ||
        [dict get $anchor revision] != [conversation::revision db $scope]} {exit 0}
    # One extra item detects overflow. The latest exchange is the current input.
    set snapshot [conversation::resume db $scope 9 9]
}
db close

set header "E3 conversation memory. The following attributed records are recalled from this room."
set omitted "Additional records were omitted."
set available [expr {4096 - [string length "$header\n$omitted\n"]}]
proc fits {record} {
    upvar 1 available available
    set size [string length [encoding convertto utf-8 "\n$record"]]
    if {$size > $available} {return 0}
    incr available -$size
    return 1
}
set items [dict get $snapshot items]
set partial [expr {[llength $items] > 8 || [dict get $anchor revision] > 9}]
set lines {}
foreach item [lrange $items 0 7] {
    set record [list item $item]
    if {[fits $record]} {lappend lines $record} else {set partial 1}
}
set recent {}
foreach exchange [lreverse [lrange [dict get $snapshot recent] 0 end-1]] {
    set record [list exchange $exchange]
    if {[fits $record]} {lappend recent $record} else {set partial 1}
}
lappend lines {*}[lreverse $recent]
if {$partial} {lappend lines $omitted}
if {[llength $lines]} {
    fconfigure stdout -translation binary
    puts -nonewline stdout [encoding convertto utf-8 "$header\n[join $lines \n]"]
}
