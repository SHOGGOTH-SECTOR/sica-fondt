with Ada.Command_Line;
with GNAT.OS_Lib;
with Trust_Boundary; use Trust_Boundary;

--  POSIX transport around D1. Read raw bytes through EOF. Oversize input,
--  an empty body, and read failure all leave the exit status at Failure.
procedure Screen_Hermes_Text with SPARK_Mode => Off is
   Input  : String (1 .. Max_Text_Length + 1);
   Used   : Natural := 0;
   Count  : Integer;
   Msg    : Border_Message;
   Status : Operation_Status;
begin
   Ada.Command_Line.Set_Exit_Status (Ada.Command_Line.Failure);
   case Ada.Command_Line.Argument_Count is
      when 0 =>
         Msg.Provenance := User_Input;
      when 1 =>
         if Ada.Command_Line.Argument (1) /= "--recall" then
            return;
         end if;
         Msg.Provenance := Memory_Recall;
      when others =>
         return;
   end case;
   while Used < Input'Length loop
      Count := GNAT.OS_Lib.Read
        (GNAT.OS_Lib.Standin, Input (Used + 1)'Address, Input'Length - Used);
      if Count < 0 then
         return;
      end if;
      exit when Count = 0;
      Used := Used + Count;
   end loop;
   if Used = 0 or else Used > Max_Text_Length then
      return;
   end if;
   Msg.Payload.Length := Used;
   Msg.Payload.Data (1 .. Used) := Input (1 .. Used);
   Check_Message (Msg, Status);
   if Status = OK then
      Ada.Command_Line.Set_Exit_Status (Ada.Command_Line.Success);
   end if;
end Screen_Hermes_Text;
