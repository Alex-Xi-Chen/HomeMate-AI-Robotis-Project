/* HM-H743 VIT6, internal flash boot, DTCM for stack and data. */
ENTRY(Reset_Handler)
MEMORY
{
  FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 2048K
  DTCM (rwx) : ORIGIN = 0x20000000, LENGTH = 128K
}
_stack_top = ORIGIN(DTCM) + LENGTH(DTCM);
SECTIONS
{
  .vectors : { KEEP(*(.vectors)) } > FLASH
  .text : { *(.text*) *(.rodata*) . = ALIGN(4); } > FLASH
  .ARM.exidx : { *(.ARM.exidx*) } > FLASH
  .data : {
    . = ALIGN(4); _data_start = .;
    *(.data*) . = ALIGN(4); _data_end = .;
  } > DTCM AT>FLASH
  _data_image = LOADADDR(.data);
  .bss (NOLOAD) : {
    . = ALIGN(4); _zero_start = .;
    *(.bss*) *(COMMON) . = ALIGN(4); _zero_end = .;
  } > DTCM
  ASSERT(_zero_end + 16384 <= _stack_top, "DTCM overflow or stack too small")
}
