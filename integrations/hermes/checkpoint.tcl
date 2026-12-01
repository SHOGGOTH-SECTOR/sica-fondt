# Internal writer invoked after D1 admits the exact UTF-8 bytes on stdin.
source [file join [file dirname [info script]] .. .. core src rag conversation.tcl]
lassign $argv database platform profile server room speaker id
set scope [list [list $platform $profile $server] $room]
fconfigure stdin -translation binary
set text [encoding convertfrom utf-8 [read stdin]]
set exchange [dict create id $id speaker $speaker provenance User_Input text $text]
sqlite3 db $database
conversation::init db
db transaction immediate {
    set previous [conversation::revision db $scope]
    conversation::record db $scope $previous $exchange {}
}
db close
