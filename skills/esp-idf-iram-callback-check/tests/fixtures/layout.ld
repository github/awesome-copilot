/* Explicit address model only. Not an ESP-IDF production linker script. */
ENTRY(on_sent)
MEMORY {
 internal_code (rx) : ORIGIN = 0x40380000, LENGTH = 64K
 mapped_code (rx) : ORIGIN = 0x42000020, LENGTH = 64K
 internal_data (rw) : ORIGIN = 0x3fc90000, LENGTH = 8K
}
SECTIONS {
 .iram0.text : { *(.iram1.literal* .iram1 .iram1.*) } > internal_code
 .flash.text : { *(.literal .literal.* .text .text.*) } > mapped_code
 .dram0.data : { *(.data .data.*) } > internal_data
}
