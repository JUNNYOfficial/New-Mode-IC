`timescale 1ns/1ps

module spi_slave_mode0;
    reg clk = 0;
    reg rst_n = 0;
    reg sclk = 0;
    reg cs_n = 0;
    reg mosi = 0;
    wire miso;
    wire rx_valid;
    wire [7:0] rx_byte;
    integer seen = 0;

    always #2 clk = ~clk;

    SPI_Slave #(.SPI_MODE(0)) dut (
        .i_Rst_L(rst_n), .i_Clk(clk), .o_RX_DV(rx_valid), .o_RX_Byte(rx_byte),
        .i_TX_DV(1'b0), .i_TX_Byte(8'h00), .i_SPI_Clk(sclk),
        .o_SPI_MISO(miso), .i_SPI_MOSI(mosi), .i_SPI_CS_n(cs_n)
    );

    task send_byte(input [7:0] value);
        integer bit_index;
        begin
            for (bit_index = 7; bit_index >= 0; bit_index = bit_index - 1) begin
                mosi = value[bit_index];
                #16 sclk = 1;
                #16 sclk = 0;
            end
        end
    endtask

    always @(negedge clk) begin
        if (rst_n && rx_valid) begin
            case (seen)
                0: if (rx_byte !== 8'hA6) $fatal(1, "first byte mismatch");
                1: if (rx_byte !== 8'h3D) $fatal(1, "second byte mismatch");
                default: $fatal(1, "extra RX valid pulse");
            endcase
            seen = seen + 1;
        end
    end

    initial begin
        #8 cs_n = 1;
        #8 rst_n = 1;
        #12;
        if (miso !== 1'bz) $fatal(1, "MISO driven while deselected");
        cs_n = 0;
        send_byte(8'hA6);
        send_byte(8'h3D);
        #24 cs_n = 1;
        #24;
        if (seen != 2) $fatal(1, "missing RX valid pulses");
        if (miso !== 1'bz) $fatal(1, "MISO driven after deselect");
        $display("PASS SPI mode 0: two RX bytes and chip-select release");
        $finish;
    end

    initial #2000 $fatal(1, "timeout");
endmodule
